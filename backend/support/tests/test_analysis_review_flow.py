import json
from unittest.mock import Mock

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_MANAGER_GROUP
from ai.errors import LLMTimeoutError
from ai.schemas import LLMResponse, LLMUsage
from ai.testing import FakeLLMClient
from ai.workflow import service as workflow_service
from support.models import AIAnalysis, AIStageExecution, DraftResponse, Message

from . import postgres_model_tests

pytestmark = postgres_model_tests
PRIVATE = "private provider details"
CANDIDATE = "Could you share your order reference?"


def _response(payload):
    return LLMResponse(
        json.dumps(payload), "fake", "test-model", usage=LLMUsage(output_tokens=0)
    )


def _session(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    token = client.get(reverse("accounts:csrf")).json()["csrfToken"]
    return client, {"HTTP_X_CSRFTOKEN": token}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "outcome,error_code,calls,recorded",
    [
        ("success", None, 4, 4),
        ("stage_failure", "timeout", 2, 2),
        ("blocked", "draft_withheld", 4, 4),
        ("record_failure", "internal", 2, 1),
    ],
)
def test_analysis_worker_and_human_review(
    outcome,
    error_code,
    calls,
    recorded,
    message,
    agent_user,
    django_user_model,
    support_groups,
    monkeypatch,
):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "unused-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    findings = (
        [{"code": "unsupported_claim", "explanation": CANDIDATE}]
        if outcome == "blocked"
        else []
    )
    responses = [
        _response({"category": "shipping", "explanation": "Tracking question."}),
        _response(
            {
                "sentiment": "neutral",
                "urgency": "normal",
                "sentiment_explanation": "Factual wording.",
                "urgency_explanation": "No stated deadline.",
            }
        ),
        _response(
            {
                "draft_text": CANDIDATE,
                "needs_information": True,
                "information_needed": ["order reference"],
            }
        ),
        _response({"findings": findings}),
    ]
    if outcome == "stage_failure":
        responses[1] = LLMTimeoutError(PRIVATE, retryable=True)
    stage_clients = [FakeLLMClient(response) for response in responses]
    remaining = iter(stage_clients)

    def generate(*args, **kwargs):
        assert not connection.in_atomic_block
        return next(remaining).generate(*args, **kwargs)

    factory = Mock(return_value=Mock(generate=generate))
    monkeypatch.setattr(workflow_service, "get_llm_client", factory)
    if outcome == "record_failure":
        create = AIStageExecution.objects.create

        def fail_after_insert(**kwargs):
            execution = create(**kwargs)
            if execution.stage == "sentiment_urgency":
                raise IntegrityError(PRIVATE)
            return execution

        monkeypatch.setattr(AIStageExecution.objects, "create", fail_after_insert)

    parent = [message.conversation_id, message.pk]
    submit_url = reverse("support:message-analysis", args=parent)
    assert APIClient().post(submit_url).status_code == 403
    agent, edit_headers = _session(agent_user)
    queued = agent.post(submit_url, {}, format="json", **edit_headers)
    assert queued.status_code == 202 and queued.json()["status"] == "queued"
    factory.assert_not_called()

    call_command("run_analysis_worker", once=True)

    factory.assert_called_once()
    assert [len(fake.calls) for fake in stage_clients] == [1] * calls + [0] * (
        4 - calls
    )
    status_response = agent.get(queued["Location"])
    assert status_response.status_code == 200
    job = status_response.json()
    assert job["error_code"] == error_code
    assert "executions" not in job and PRIVATE not in status_response.content.decode()
    executions = list(AIStageExecution.objects.filter(job_id=job["id"]).order_by("id"))
    assert len(executions) == recorded
    assert executions[0].output_tokens == 0
    assert executions[0].input_tokens is None
    if error_code is not None:
        assert job["status"] == "failed"
        assert job["analysis"] is job["draft"] is None
        assert CANDIDATE not in status_response.content.decode()
        assert not AIAnalysis.objects.exists() and not DraftResponse.objects.exists()
        assert Message.objects.count() == 1
        return

    assert job["status"] == "succeeded" and job["draft"]["requires_human_review"]
    assert job["draft"]["text"] == CANDIDATE
    assert AIAnalysis.objects.get().message_id == message.pk
    draft = DraftResponse.objects.get(message=message)
    detail = reverse("support:draft-detail", args=[*parent, draft.pk])
    review = reverse("support:draft-review", args=[*parent, draft.pk])
    manager = django_user_model.objects.create_user(username="review-flow-manager")
    manager.groups.add(support_groups[SUPPORT_MANAGER_GROUP])
    reviewer, review_headers = _session(manager)
    version = reviewer.get(detail).json()["updated_at"]

    decision = {"decision": "approved", "expected_updated_at": version}
    assert (
        agent.post(review, decision, format="json", **edit_headers).status_code == 403
    )
    edited = agent.patch(
        detail,
        {"text": "Please share your order reference.", "expected_updated_at": version},
        format="json",
        **edit_headers,
    )
    assert edited.status_code == 200
    assert (
        reviewer.post(review, decision, format="json", **review_headers).status_code
        == 409
    )
    decision["expected_updated_at"] = edited.json()["updated_at"]
    approved = reviewer.post(review, decision, format="json", **review_headers)
    assert approved.status_code == 200
    draft.refresh_from_db()
    assert draft.status == "approved" and draft.reviewed_by_id == manager.pk
    assert draft.reviewed_at is not None
    assert draft.content == "Please share your order reference."
    assert Message.objects.count() == 1
    factory.assert_called_once()
