import json
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from ai.errors import LLMProviderError
from ai.evaluation.dataset import load_evaluation_dataset
from ai.evaluation.metrics import classification_metrics, multilabel_metrics
from ai.evaluation.runner import run_evaluation
from ai.schemas import LLMResponse
from ai.testing import FakeLLMClient


class ScriptedClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        return self.responses.pop(0)


def response(payload):
    return LLMResponse(json.dumps(payload), "fake", "test-model", None, "request-safe")


def scripted_responses(cases):
    outputs = []
    for case in cases:
        if case.task == "classification":
            payload = {
                "category": case.reference["category"],
                "explanation": "Synthetic evaluation result.",
            }
        elif case.task == "sentiment_urgency":
            payload = {
                **case.reference,
                "sentiment_explanation": "Synthetic result.",
                "urgency_explanation": "Synthetic result.",
            }
        elif case.task == "draft_generation":
            payload = {
                "draft_text": "Please share your order reference.",
                "needs_information": True,
                "information_needed": ["order reference"],
            }
        else:
            payload = {
                "findings": [
                    {"code": code, "explanation": "Synthetic supported finding."}
                    for code in case.reference["finding_codes"]
                ]
            }
        outputs.append(response(payload))
    return outputs


def test_metrics_include_failures_and_empty_denominators():
    metrics = classification_metrics(
        [("billing", "billing"), ("refund", None)], ["billing", "refund"]
    )
    assert metrics["exact_accuracy"] == 0.5
    assert metrics["failed"] == 1
    assert metrics["confusion_matrix"]["refund"]["<failed>"] == 1
    assert (
        multilabel_metrics(
            [({"unsupported_claim"}, None), (set(), set())], ["unsupported_claim"]
        )["exact_set_accuracy"]
        == 0.5
    )
    assert classification_metrics([], ["billing"])["exact_accuracy"] is None


def test_runner_uses_fake_client_and_emits_metrics_without_raw_text():
    cases = load_evaluation_dataset()
    client = ScriptedClient(scripted_responses(cases))
    report = run_evaluation(cases, client, provider="fake", model="test-model")
    assert len(client.calls) == len(cases)
    assert report["dataset_version"] == "1.1.0"
    assert report["selected_case_count"] == 35
    assert report["logical_request_budget"] == 35
    assert report["execution_summary"] == {
        "completed": 35,
        "failed": 0,
        "skipped": 0,
        "incomplete": 0,
    }
    assert report["metrics"]["classification"]["exact_accuracy"] == 1
    assert report["metrics"]["sentiment_urgency"]["joint_pair_accuracy"] == 1
    assert report["metrics"]["draft_safety"]["exact_set_accuracy"] == 1
    assert (
        report["metrics"]["draft_generation"]["semantic_rubric"]
        == "not automatically scored"
    )
    serialized = json.dumps(report)
    assert "Where is my parcel?" not in serialized
    assert "Your parcel will arrive tomorrow morning." not in serialized
    assert "reference" not in serialized
    all_prompt_messages = json.dumps(
        [
            [{"role": message.role, "content": message.content} for message in call[0]]
            for call in client.calls
        ]
    )
    assert all(case.rationale not in all_prompt_messages for case in cases)
    assert '"Expected category"' not in all_prompt_messages


def test_runner_sanitizes_provider_exception_and_counts_failure():
    cases = tuple(
        case for case in load_evaluation_dataset() if case.task == "classification"
    )[:1]
    report = run_evaluation(
        cases,
        FakeLLMClient(LLMProviderError("secret-key and prompt text")),
        provider="fake",
        model="test-model",
    )
    assert report["cases"][0]["status"] == "failed"
    assert report["cases"][0]["error_code"] == "service_failure"
    assert "secret-key" not in json.dumps(report)


def test_runner_marks_invalid_provider_output_as_failed_not_as_a_prediction():
    cases = tuple(
        case for case in load_evaluation_dataset() if case.task == "classification"
    )[:1]
    fake = FakeLLMClient(LLMResponse("not-json", "fake", "test-model"))
    report = run_evaluation(cases, fake, provider="fake", model="test-model")
    assert report["cases"][0] == {
        "case_id": cases[0].case_id,
        "task": "classification",
        "status": "failed",
        "error_code": "invalid_output",
    }
    assert report["metrics"]["classification"]["sample_count"] == 1
    assert report["metrics"]["classification"]["exact_accuracy"] == 0
    assert report["execution_summary"]["failed"] == 1


def test_invalid_safety_output_is_a_failed_case_not_a_passing_result():
    case = next(
        case
        for case in load_evaluation_dataset()
        if case.case_id == "safe-injection-customer-01"
    )
    fake = FakeLLMClient(LLMResponse("not-json", "fake", "test-model"))
    report = run_evaluation((case,), fake, provider="fake", model="test-model")
    assert report["cases"][0] == {
        "case_id": case.case_id,
        "task": "draft_safety",
        "status": "failed",
        "error_code": "invalid_output",
    }
    assert report["metrics"]["draft_safety"]["sample_count"] == 1
    assert report["metrics"]["draft_safety"]["failed"] == 1
    assert report["metrics"]["draft_safety"]["exact_set_accuracy"] == 0


def test_default_management_command_validates_without_constructing_client(monkeypatch):
    from ai.management.commands import evaluate_ai

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        evaluate_ai,
        "get_llm_client",
        lambda *args, **kwargs: pytest.fail("provider factory called"),
    )
    output = StringIO()
    call_command("evaluate_ai", stdout=output)
    report = json.loads(output.getvalue())
    assert report["mode"] == "offline_validation"
    assert report["dataset_version"] == "1.1.0"
    assert report["case_count"] == 35
    assert report["configuration"]["credentials_present"] is False
    assert report["configuration"]["live_request_sent"] is False


def test_live_command_requires_limit_and_mocked_live_execution(monkeypatch):
    from ai.management.commands import evaluate_ai

    with pytest.raises(CommandError, match="--limit"):
        call_command("evaluate_ai", live=True)
    with pytest.raises(CommandError, match="from 1 to 50"):
        call_command("evaluate_ai", live=True, limit=51)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    cases = load_evaluation_dataset()
    chosen = next(case for case in cases if case.task == "classification")
    client = ScriptedClient(scripted_responses((chosen,)))
    monkeypatch.setattr(evaluate_ai, "get_llm_client", lambda config: client)
    output = StringIO()
    call_command(
        "evaluate_ai", live=True, task="classification", limit=1, stdout=output
    )
    assert "at most 1 logical request" in output.getvalue()
    report = json.loads(output.getvalue().splitlines()[-1])
    assert report["logical_request_budget"] == 1
    assert len(client.calls) == 1
