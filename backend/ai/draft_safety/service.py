from ..client import LLMClient
from ..configuration import DEFAULT_OUTPUT_TOKENS
from ..conversation_context import ConversationHistory
from ..schemas import MIN_OUTPUT_TOKENS
from .errors import InvalidDraftSafetyInput
from .prompts import (
    CONTEXT_PROMPT_VERSION,
    EVIDENCE_PROMPT_VERSION,
    PROMPT_VERSION,
    build_safety_messages,
)
from .schemas import DraftSafetyRequest, DraftSafetyResult, parse_safety_findings

SAFETY_OUTPUT_TOKENS = DEFAULT_OUTPUT_TOKENS


class DraftSafetyChecker:
    def __init__(
        self, llm_client: LLMClient, *, max_output_tokens: int = SAFETY_OUTPUT_TOKENS
    ):
        if (
            type(max_output_tokens) is not int
            or not MIN_OUTPUT_TOKENS <= max_output_tokens <= SAFETY_OUTPUT_TOKENS
        ):
            raise InvalidDraftSafetyInput(
                f"Safety output tokens must be an integer from {MIN_OUTPUT_TOKENS} to {SAFETY_OUTPUT_TOKENS}."
            )
        self._llm_client = llm_client
        self._max_output_tokens = max_output_tokens

    def check(
        self, request: DraftSafetyRequest, *, history: ConversationHistory = ()
    ) -> DraftSafetyResult:
        if not isinstance(request, DraftSafetyRequest):
            raise InvalidDraftSafetyInput("Provide a DraftSafetyRequest.")
        response = self._llm_client.generate(
            build_safety_messages(request, history=history),
            max_output_tokens=self._max_output_tokens,
        )
        prompt_version = CONTEXT_PROMPT_VERSION if history else PROMPT_VERSION
        if request.evidence:
            prompt_version = EVIDENCE_PROMPT_VERSION
        return DraftSafetyResult(
            findings=parse_safety_findings(response.text),
            prompt_version=prompt_version,
            provider=response.provider,
            model=response.model,
            usage=response.usage,
            provider_request_id=response.provider_request_id,
            finish_reason=response.finish_reason,
        )
