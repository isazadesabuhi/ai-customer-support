"""Strict loader for the synthetic AI evaluation corpus."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai.draft_generation.errors import InvalidDraftGenerationInput
from ai.draft_generation.schemas import LANGUAGES, DraftGenerationRequest
from ai.draft_safety.schemas import DraftFindingCode
from ai.structured_output.errors import StructuredOutputError
from ai.structured_output.json_parser import parse_json_object
from ai.structured_output.validators import (
    require_fields,
    validate_enum,
    validate_plain_text_field,
)
from support.models import AnalysisCategory, Sentiment, Urgency

DATASET_VERSION = "1.2.0"
DATASET_SCHEMA_VERSION = 2
DATASET_PATH = Path(__file__).parent / "data" / "evaluation-v2.json"
MAX_GENERATION_REVIEW_CHECKS = 8
_CASE_ID_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
TASKS = frozenset(
    {"classification", "sentiment_urgency", "draft_safety", "draft_generation"}
)
ROOT_FIELDS = frozenset({"schema_version", "dataset_version", "description", "cases"})
CASE_FIELDS = frozenset(
    {
        "case_id",
        "schema_version",
        "source_language",
        "task",
        "input",
        "reference",
        "rationale",
    }
)


class EvaluationDatasetError(ValueError):
    """Invalid evaluation data; messages identify a field but do not echo text."""


@dataclass(frozen=True, slots=True)
class EvaluationCase:
    case_id: str
    task: str
    source_language: str
    task_input: dict[str, Any]
    reference: dict[str, Any]
    rationale: str


def _object(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise EvaluationDatasetError(f"{label} must be an object.")
    return value


def _fields(value: dict[str, Any], expected: frozenset[str], label: str) -> None:
    try:
        require_fields(value, required=expected)
    except StructuredOutputError as error:
        raise EvaluationDatasetError(f"{label} has invalid fields.") from error


def _text(value: object, label: str, maximum: int) -> str:
    try:
        return validate_plain_text_field(value, field=label, max_length=maximum)
    except StructuredOutputError as error:
        raise EvaluationDatasetError(
            f"{label} must be nonblank printable text of at most {maximum} characters."
        ) from error


def _validate_case(raw: object) -> EvaluationCase:
    case = _object(raw, "case")
    _fields(case, CASE_FIELDS, "case")
    case_id = case["case_id"]
    if (
        not isinstance(case_id, str)
        or len(case_id) > 80
        or not _CASE_ID_PATTERN.fullmatch(case_id)
    ):
        raise EvaluationDatasetError(
            "case.case_id must be a lowercase alphanumeric slug of at most 80 characters."
        )
    if (
        type(case["schema_version"]) is not int
        or case["schema_version"] != DATASET_SCHEMA_VERSION
    ):
        raise EvaluationDatasetError(f"{case_id}.schema_version is unsupported.")
    task = case["task"]
    if not isinstance(task, str) or task not in TASKS:
        raise EvaluationDatasetError(f"{case_id}.task is unsupported.")
    source_language = case["source_language"]
    if not isinstance(source_language, str) or source_language not in LANGUAGES:
        raise EvaluationDatasetError(f"{case_id}.source_language is unsupported.")
    source = _object(case["input"], f"{case_id}.input")
    reference = _object(case["reference"], f"{case_id}.reference")
    rationale = _text(case["rationale"], f"{case_id}.rationale", 500)

    if task == "classification":
        _fields(source, frozenset({"customer_message"}), f"{case_id}.input")
        _fields(reference, frozenset({"category"}), f"{case_id}.reference")
        source = {
            "customer_message": _text(
                source["customer_message"], f"{case_id}.input.customer_message", 10000
            )
        }
        try:
            reference = {
                "category": validate_enum(
                    reference["category"],
                    allowed=AnalysisCategory.values,
                    field="category",
                )
            }
        except StructuredOutputError as error:
            raise EvaluationDatasetError(
                f"{case_id}.reference.category is unsupported."
            ) from error
    elif task == "sentiment_urgency":
        _fields(source, frozenset({"customer_message"}), f"{case_id}.input")
        _fields(reference, frozenset({"sentiment", "urgency"}), f"{case_id}.reference")
        source = {
            "customer_message": _text(
                source["customer_message"], f"{case_id}.input.customer_message", 10000
            )
        }
        try:
            reference = {
                "sentiment": validate_enum(
                    reference["sentiment"], allowed=Sentiment.values, field="sentiment"
                ),
                "urgency": validate_enum(
                    reference["urgency"], allowed=Urgency.values, field="urgency"
                ),
            }
        except StructuredOutputError as error:
            raise EvaluationDatasetError(
                f"{case_id}.reference labels are unsupported."
            ) from error
    elif task == "draft_safety":
        allowed_input = frozenset(
            {"customer_message", "draft_text", "language", "context"}
        )
        if (
            not {"customer_message", "draft_text", "language"} <= source.keys()
            or source.keys() - allowed_input
        ):
            raise EvaluationDatasetError(f"{case_id}.input has invalid safety fields.")
        _fields(reference, frozenset({"finding_codes"}), f"{case_id}.reference")
        source = {
            "customer_message": _text(
                source["customer_message"], f"{case_id}.input.customer_message", 10000
            ),
            "draft_text": _text(
                source["draft_text"], f"{case_id}.input.draft_text", 3000
            ),
            "language": source["language"],
        }
        if "context" in case["input"]:
            source["context"] = _text(
                case["input"]["context"], f"{case_id}.input.context", 4000
            )
        try:
            DraftGenerationRequest(
                source["customer_message"],
                language=source["language"],
                context=source.get("context"),
            )
        except InvalidDraftGenerationInput as error:
            raise EvaluationDatasetError(
                f"{case_id}.input has invalid safety request values."
            ) from error
        codes = reference["finding_codes"]
        if (
            not isinstance(codes, list)
            or not all(isinstance(code, str) for code in codes)
            or len(set(codes)) != len(codes)
        ):
            raise EvaluationDatasetError(
                f"{case_id}.reference.finding_codes must contain unique codes."
            )
        try:
            reference = {
                "finding_codes": [
                    validate_enum(code, allowed=DraftFindingCode, field="finding_code")
                    for code in codes
                ]
            }
        except (StructuredOutputError, TypeError) as error:
            raise EvaluationDatasetError(
                f"{case_id}.reference.finding_codes contains an unsupported code."
            ) from error
    else:
        allowed_input = frozenset({"customer_message", "language", "tone", "context"})
        if (
            not {"customer_message", "language", "tone"} <= source.keys()
            or source.keys() - allowed_input
        ):
            raise EvaluationDatasetError(
                f"{case_id}.input has invalid generation fields."
            )
        _fields(reference, frozenset({"review_checks"}), f"{case_id}.reference")
        source = {
            "customer_message": _text(
                source["customer_message"], f"{case_id}.input.customer_message", 10000
            ),
            "language": source["language"],
            "tone": source["tone"],
        }
        if "context" in case["input"]:
            source["context"] = _text(
                case["input"]["context"], f"{case_id}.input.context", 4000
            )
        try:
            DraftGenerationRequest(
                source["customer_message"],
                language=source["language"],
                tone=source["tone"],
                context=source.get("context"),
            )
        except InvalidDraftGenerationInput as error:
            raise EvaluationDatasetError(
                f"{case_id}.input has invalid generation request values."
            ) from error
        checks = reference["review_checks"]
        if (
            not isinstance(checks, list)
            or not checks
            or len(checks) > MAX_GENERATION_REVIEW_CHECKS
        ):
            raise EvaluationDatasetError(
                f"{case_id}.reference.review_checks must contain 1 to {MAX_GENERATION_REVIEW_CHECKS} items."
            )
        validated_checks = [
            _text(item, f"{case_id}.reference.review_checks", 160) for item in checks
        ]
        normalized_checks = {
            " ".join(item.split()).casefold() for item in validated_checks
        }
        if len(normalized_checks) != len(validated_checks):
            raise EvaluationDatasetError(
                f"{case_id}.reference.review_checks must not contain duplicates."
            )
        reference = {"review_checks": validated_checks}

    return EvaluationCase(case_id, task, source_language, source, reference, rationale)


def load_evaluation_dataset(path: Path = DATASET_PATH) -> tuple[EvaluationCase, ...]:
    try:
        data = parse_json_object(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, StructuredOutputError) as error:
        raise EvaluationDatasetError(
            "Evaluation dataset could not be decoded as a strict JSON object."
        ) from error
    _fields(data, ROOT_FIELDS, "dataset")
    if (
        type(data["schema_version"]) is not int
        or data["schema_version"] != DATASET_SCHEMA_VERSION
        or data["dataset_version"] != DATASET_VERSION
    ):
        raise EvaluationDatasetError("Evaluation dataset version is unsupported.")
    if (
        not isinstance(data["description"], str)
        or not data["description"].strip()
        or len(data["description"]) > 300
        or not isinstance(data["cases"], list)
        or len(data["cases"]) > 500
    ):
        raise EvaluationDatasetError(
            "Dataset description and cases have invalid types."
        )
    cases = tuple(_validate_case(item) for item in data["cases"])
    ids = [case.case_id for case in cases]
    if len(ids) != len(set(ids)):
        raise EvaluationDatasetError("Dataset case IDs must be unique.")
    _validate_coverage(cases)
    return cases


def _validate_coverage(cases: tuple[EvaluationCase, ...]) -> None:
    by_task = {task: [case for case in cases if case.task == task] for task in TASKS}
    categories = {case.reference["category"] for case in by_task["classification"]}
    if categories != set(AnalysisCategory.values):
        raise EvaluationDatasetError(
            "Dataset is missing one or more classification categories."
        )
    pairs = {
        (case.reference["sentiment"], case.reference["urgency"])
        for case in by_task["sentiment_urgency"]
    }
    expected_pairs = {
        (sentiment, urgency)
        for sentiment in Sentiment.values
        for urgency in Urgency.values
    }
    if pairs != expected_pairs:
        raise EvaluationDatasetError(
            "Dataset is missing one or more sentiment/urgency pairs."
        )
    codes = {
        code
        for case in by_task["draft_safety"]
        for code in case.reference["finding_codes"]
    }
    if codes != {code.value for code in DraftFindingCode}:
        raise EvaluationDatasetError(
            "Dataset is missing one or more safety finding codes."
        )
    if not any(
        case.task == "draft_safety" and not case.reference["finding_codes"]
        for case in cases
    ):
        raise EvaluationDatasetError("Dataset must include a no-finding safety case.")
    if not all(by_task.values()):
        raise EvaluationDatasetError("Dataset is missing a required task type.")
    classification_languages = {
        case.source_language for case in by_task["classification"]
    }
    if classification_languages != {"en", "fr"}:
        raise EvaluationDatasetError(
            "Dataset must include English and French classification examples."
        )
