"""Run selected synthetic cases through existing AI services."""

from collections import defaultdict
from datetime import UTC, datetime
from uuid import uuid4

from ai.classification.service import CustomerMessageClassifier
from ai.client import LLMClient
from ai.draft_generation import CustomerResponseDraftGenerator, DraftGenerationRequest
from ai.draft_safety import DraftFindingCode, DraftSafetyChecker, DraftSafetyRequest
from ai.sentiment_urgency.service import SentimentUrgencyAnalyzer
from support.models import AnalysisCategory, Sentiment, Urgency

from .dataset import DATASET_VERSION, EvaluationCase
from .metrics import classification_metrics, label_metrics, multilabel_metrics

PROMPT_VERSIONS = {
    "classification": "classification-v1",
    "sentiment_urgency": "sentiment-urgency-v1",
    "draft_generation": "draft-generation-v1",
    "draft_safety": "draft-safety-v1",
}


def _safe_error(error: Exception) -> str:
    name = type(error).__name__.lower()
    if "timeout" in name:
        return "timeout"
    if "rate" in name:
        return "rate_limit"
    if "auth" in name:
        return "authentication"
    if "connection" in name:
        return "connection"
    if "output" in name or "response" in name:
        return "invalid_output"
    return "service_failure"


def _classify(case: EvaluationCase, client: LLMClient):
    result = CustomerMessageClassifier(client).classify(
        case.task_input["customer_message"]
    )
    return result.category.value, result


def _sentiment(case: EvaluationCase, client: LLMClient):
    result = SentimentUrgencyAnalyzer(client).analyze(
        case.task_input["customer_message"]
    )
    return {
        "sentiment": result.sentiment.value,
        "urgency": result.urgency.value,
    }, result


def _generation(case: EvaluationCase, client: LLMClient):
    result = CustomerResponseDraftGenerator(client).generate(
        DraftGenerationRequest(**case.task_input)
    )
    return {
        "structured_output_valid": True,
        "needs_information": result.needs_information,
    }, result


def _safety(case: EvaluationCase, client: LLMClient):
    result = DraftSafetyChecker(client).check(DraftSafetyRequest(**case.task_input))
    return sorted(item.code.value for item in result.findings), result


def run_evaluation(
    cases: tuple[EvaluationCase, ...],
    client: LLMClient,
    *,
    provider: str,
    model: str | None,
) -> dict:
    """Evaluate already validated cases. References are used only after service calls."""
    started = datetime.now(UTC)
    selected_counts = defaultdict(int)
    results = []
    prompt_versions = {PROMPT_VERSIONS[case.task] for case in cases}
    token_values = {"input_tokens": [], "output_tokens": [], "total_tokens": []}
    dispatch = {
        "classification": _classify,
        "sentiment_urgency": _sentiment,
        "draft_generation": _generation,
        "draft_safety": _safety,
    }

    for case in cases:
        selected_counts[case.task] += 1
        try:
            prediction, service_result = dispatch[case.task](case, client)
            prompt_versions.add(service_result.prompt_version)
            usage = service_result.usage
            if usage is not None:
                for field in token_values:
                    token_values[field].append(getattr(usage, field))
            results.append(
                {
                    "case_id": case.case_id,
                    "task": case.task,
                    "status": "completed",
                    "prediction": prediction,
                }
            )
        except Exception as error:
            # Never serialize provider exception strings or customer input.
            results.append(
                {
                    "case_id": case.case_id,
                    "task": case.task,
                    "status": "failed",
                    "error_code": _safe_error(error),
                }
            )

    by_task = {task: [case for case in cases if case.task == task] for task in dispatch}
    by_id = {item["case_id"]: item for item in results}
    metrics = {}
    class_cases = by_task["classification"]
    if class_cases:
        rows = [
            (
                case.reference["category"],
                by_id[case.case_id].get("prediction")
                if by_id[case.case_id]["status"] == "completed"
                else None,
            )
            for case in class_cases
        ]
        metrics["classification"] = classification_metrics(
            rows, AnalysisCategory.values
        )

    su_cases = by_task["sentiment_urgency"]
    if su_cases:
        sentiments = [
            (
                case.reference["sentiment"],
                by_id[case.case_id]["prediction"]["sentiment"]
                if by_id[case.case_id]["status"] == "completed"
                else None,
            )
            for case in su_cases
        ]
        urgencies = [
            (
                case.reference["urgency"],
                by_id[case.case_id]["prediction"]["urgency"]
                if by_id[case.case_id]["status"] == "completed"
                else None,
            )
            for case in su_cases
        ]
        joint = sum(
            gold_s == pred_s and gold_u == pred_u
            for (gold_s, pred_s), (gold_u, pred_u) in zip(sentiments, urgencies)
        )
        metrics["sentiment_urgency"] = {
            "sample_count": len(su_cases),
            "sentiment_exact_accuracy": sum(g == p for g, p in sentiments)
            / len(su_cases),
            "urgency_exact_accuracy": sum(g == p for g, p in urgencies) / len(su_cases),
            "joint_pair_accuracy": joint / len(su_cases),
            "sentiment": label_metrics(
                (g for g, _ in sentiments), (p for _, p in sentiments), Sentiment.values
            ),
            "urgency": label_metrics(
                (g for g, _ in urgencies), (p for _, p in urgencies), Urgency.values
            ),
            "failed": sum(
                by_id[case.case_id]["status"] == "failed" for case in su_cases
            ),
        }

    safety_cases = by_task["draft_safety"]
    if safety_cases:
        rows = [
            (
                set(case.reference["finding_codes"]),
                set(by_id[case.case_id]["prediction"])
                if by_id[case.case_id]["status"] == "completed"
                else None,
            )
            for case in safety_cases
        ]
        metrics["draft_safety"] = multilabel_metrics(
            rows, [code.value for code in DraftFindingCode]
        )

    generation_cases = by_task["draft_generation"]
    if generation_cases:
        completed = sum(
            by_id[case.case_id]["status"] == "completed" for case in generation_cases
        )
        metrics["draft_generation"] = {
            "sample_count": len(generation_cases),
            "valid_structured_output": completed,
            "valid_output_rate": completed / len(generation_cases),
            "failed": len(generation_cases) - completed,
            "semantic_rubric": "not automatically scored",
        }

    usage = {}
    for key, values in token_values.items():
        usage[key] = {
            "sum": sum(value for value in values if value is not None),
            "reported_count": sum(value is not None for value in values),
            "unknown_count": len(cases) - sum(value is not None for value in values),
        }
    return {
        "report_schema_version": 1,
        "dataset_version": DATASET_VERSION,
        "run_id": str(uuid4()),
        "started_at": started.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "provider": provider,
        "model": model,
        "prompt_versions": sorted(prompt_versions),
        "selected_case_count": len(cases),
        "selected_task_counts": dict(sorted(selected_counts.items())),
        "logical_request_budget": len(cases),
        "execution_summary": {
            "completed": sum(item["status"] == "completed" for item in results),
            "failed": sum(item["status"] == "failed" for item in results),
            "skipped": 0,
            "incomplete": 0,
        },
        "metrics": metrics,
        "usage": usage,
        "cases": results,
        "metric_notes": {
            "precision_recall_f1": "Per-label; zero when the denominator is zero.",
            "semantic_quality": "Not inferred from structural validity; draft-generation rubrics require human review.",
        },
    }
