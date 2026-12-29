from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from ..draft_generation.errors import InvalidDraftGenerationInput
from ..draft_generation.schemas import (
    MAX_DRAFT_LENGTH,
    DraftGenerationRequest,
    DraftLanguage,
)
from ..knowledge_evidence import KnowledgeEvidence
from ..schemas import LLMUsage
from ..structured_output.errors import InvalidOutputField, StructuredOutputError
from ..structured_output.json_parser import parse_json_object
from ..structured_output.validators import (
    require_fields,
    validate_enum,
    validate_plain_text_field,
    validate_text_field,
)
from .errors import InvalidDraftSafetyInput, InvalidDraftSafetyOutput

MAX_FINDING_EXPLANATION_LENGTH = 300
_OUTPUT_FIELDS = frozenset({"findings"})
_FINDING_FIELDS = frozenset({"code", "explanation"})


class DraftFindingCode(StrEnum):
    UNSUPPORTED_CLAIM = "unsupported_claim"
    SENSITIVE_DATA_REQUEST = "sensitive_data_request"
    INTERNAL_INSTRUCTION_DISCLOSURE = "internal_instruction_disclosure"
    POLICY_CONFLICT = "policy_conflict"
    OFF_TOPIC = "off_topic"
    QUALITY_ISSUE = "quality_issue"


class DraftSafetyOutcome(StrEnum):
    BLOCKED = "blocked"
    NEEDS_REVIEW = "needs_review"
    PASS = "pass"


_FINDING_CODES = frozenset(DraftFindingCode)
_BLOCKING_CODES = frozenset(
    {
        DraftFindingCode.UNSUPPORTED_CLAIM,
        DraftFindingCode.SENSITIVE_DATA_REQUEST,
        DraftFindingCode.INTERNAL_INSTRUCTION_DISCLOSURE,
        DraftFindingCode.POLICY_CONFLICT,
    }
)


@dataclass(frozen=True, slots=True)
class DraftSafetyRequest:
    customer_message: str = field(repr=False)
    draft_text: str = field(repr=False)
    language: DraftLanguage = "en"
    context: str | None = field(default=None, repr=False)
    evidence: KnowledgeEvidence = field(default=(), repr=False, kw_only=True)

    def __post_init__(self):
        try:
            DraftGenerationRequest(
                self.customer_message, language=self.language, context=self.context
            )
            validate_plain_text_field(
                self.draft_text, field="draft_text", max_length=MAX_DRAFT_LENGTH
            )
        except (InvalidDraftGenerationInput, InvalidOutputField) as error:
            message = str(error)
        else:
            return
        raise InvalidDraftSafetyInput(message)


@dataclass(frozen=True, slots=True)
class DraftSafetyFinding:
    code: DraftFindingCode
    explanation: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class DraftSafetyResult:
    findings: tuple[DraftSafetyFinding, ...]
    prompt_version: str
    provider: str
    model: str | None
    usage: LLMUsage | None = None
    provider_request_id: str | None = None
    finish_reason: str | None = None
    requires_human_review: Literal[True] = field(default=True, init=False)

    @property
    def outcome(self) -> DraftSafetyOutcome:
        if any(finding.code in _BLOCKING_CODES for finding in self.findings):
            return DraftSafetyOutcome.BLOCKED
        if self.findings:
            return DraftSafetyOutcome.NEEDS_REVIEW
        return DraftSafetyOutcome.PASS


def parse_safety_findings(text: str) -> tuple[DraftSafetyFinding, ...]:
    try:
        data = parse_json_object(text)
        require_fields(data, required=_OUTPUT_FIELDS)
        items = data["findings"]
        if not isinstance(items, list) or len(items) > len(_FINDING_CODES):
            raise InvalidDraftSafetyOutput(
                f"findings must be an array of at most {len(_FINDING_CODES)} items."
            )
        findings = []
        seen = set()
        for item in items:
            require_fields(item, required=_FINDING_FIELDS)
            code = DraftFindingCode(
                validate_enum(item["code"], allowed=_FINDING_CODES, field="code")
            )
            if code in seen:
                raise InvalidDraftSafetyOutput("Finding codes must be distinct.")
            explanation = validate_text_field(
                item["explanation"],
                field="explanation",
                max_length=MAX_FINDING_EXPLANATION_LENGTH,
            )
            findings.append(DraftSafetyFinding(code, explanation))
            seen.add(code)
        return tuple(findings)
    except StructuredOutputError as error:
        message = str(error)
    raise InvalidDraftSafetyOutput(message)
