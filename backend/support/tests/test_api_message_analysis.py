import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Barrier
from unittest.mock import ANY, Mock
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, connections
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_AGENT_GROUP, SUPPORT_MANAGER_GROUP
from ai.classification.schemas import ClassificationResult
from ai.conversation_context import ConversationTurn
from ai.draft_generation import DraftGenerationRequest, DraftGenerationResult
from ai.draft_safety import DraftFindingCode, DraftSafetyFinding, DraftSafetyResult
from ai.errors import LLMTimeoutError
from ai.schemas import LLMResponse, LLMUsage
from ai.sentiment_urgency.schemas import SentimentUrgencyResult
from ai.workflow import (
    AIWorkflow,
    AIWorkflowError,
    AIWorkflowResult,
    WorkflowFailure,
    WorkflowStage,
)
from ai.workflow.schemas import DraftStageMetadata
from support import analysis as analysis_service
from support.analysis_jobs import JOB_LEASE, process_next_analysis_job
from support.models import (
    AIAnalysis,
    AIAnalysisQuota,
    AIStageExecution,
    AnalysisCategory,
    AnalysisJob,
    AnalysisJobStatus,
    Conversation,
    DraftResponse,
    Message,
    MessageSender,
    Sentiment,
    Urgency,
)
from support.permissions import HasSupportPermissions

from . import postgres_model_tests

pytestmark = postgres_model_tests

PRIVATE = "private-workflow-details"
DRAFT_TEXT = "Could you share your order reference so we can check?"


def analysis_url(message):
    return reverse(
        "support:message-analysis", args=[message.conversation_id, message.pk]
    )


def signed_session(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    token = client.get(reverse("accounts:csrf")).json()["csrfToken"]
    return client, {"HTTP_X_CSRFTOKEN": token}


def assert_no_artifacts():
    assert not AIAnalysis.objects.exists()
    assert not DraftResponse.objects.exists()


def process_job_response(client, queued):
    assert queued.status_code == 202
    assert process_next_analysis_job()
    response = client.get(queued["Location"])
    assert response.status_code == 200
    return response


def assert_failed_job(response, code):
    job = response.json()
    assert job["status"] == "failed"
    assert job["error_code"] == code
    assert job["analysis"] is job["draft"] is None
    assert job["started_at"] and job["finished_at"]
    assert_no_artifacts()


@pytest.fixture(autouse=True)
def fake_workflow(monkeypatch):
    for key in (
        "LLM_PROVIDER",
        "LLM_TIMEOUT_SECONDS",
        "LLM_MAX_RETRIES",
        "LLM_MAX_OUTPUT_TOKENS",
        "AI_DRAFT_DEFAULT_LANGUAGE",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-secret")
    monkeypatch.setenv("OPENAI_MODEL", "configured-test-model")
    result = AIWorkflowResult(
        classification=ClassificationResult(
            AnalysisCategory.SHIPPING,
            PRIVATE,
            "classification-test",
            "fake",
            "returned-test-model",
        ),
        sentiment_urgency=SentimentUrgencyResult(
            Sentiment.NEUTRAL,
            Urgency.NORMAL,
            PRIVATE,
            PRIVATE,
            "analysis-test",
            "fake",
            None,
        ),
        draft_metadata=DraftStageMetadata(
            "draft-test", "fake", None, None, PRIVATE, None
        ),
        safety=DraftSafetyResult((), "safety-test", "fake", None),
        draft=DraftGenerationResult(DRAFT_TEXT, False, (), "draft-test", "fake", None),
    )
    workflow = Mock()
    workflow.run.return_value = result
    workflow.detect_reply_language.return_value = "en"
    factory = Mock(return_value=workflow)
    monkeypatch.setattr(analysis_service, "get_ai_workflow", factory)
    return factory, workflow


@pytest.mark.parametrize(
    "role", [SUPPORT_AGENT_GROUP, SUPPORT_MANAGER_GROUP, "superuser"]
)
@pytest.mark.django_db(transaction=True)
def test_authorized_sessions_save_pending_pair(
    role, message, conversation, django_user_model, support_groups, fake_workflow
):
    user = django_user_model.objects.create_user(
        username="analysis-user", is_superuser=role == "superuser"
    )
    if role in support_groups:
        user.groups.add(support_groups[role])
    client, headers = signed_session(user)
    queued = client.post(analysis_url(message), {}, format="json", **headers)
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"
    assert queued.json()["analysis"] is None
    assert {"private", "no-store"} <= set(queued["Cache-Control"].split(", "))
    assert_no_artifacts()
    fake_workflow[0].assert_not_called()
    assert client.get(queued["Location"]).json() == queued.json()
    assert AnalysisJob.objects.get().requested_by == user
    call_command("run_analysis_worker", once=True)
    created = client.get(queued["Location"])

    assert created.status_code == 200
    assert {"private", "no-store"} <= set(created["Cache-Control"].split(", "))
    analysis = AIAnalysis.objects.get()
    draft = DraftResponse.objects.get()
    payload = created.json()
    assert payload["status"] == "succeeded"
    assert payload["error_code"] is None
    assert payload["started_at"] and payload["finished_at"]
    assert {key: payload[key] for key in ("analysis", "draft")} == {
        "analysis": {
            "id": str(analysis.pk),
            "message_id": str(message.pk),
            "category": "shipping",
            "sentiment": "neutral",
            "urgency": "normal",
            "confidence": None,
            "detected_language": "en",
        },
        "draft": {
            "id": str(draft.pk),
            "text": DRAFT_TEXT,
            "status": "pending",
            "requires_human_review": True,
            "language": "en",
        },
    }
    assert PRIVATE not in created.content.decode()
    assert analysis.reason == ""
    assert analysis.model_name == "returned-test-model"
    assert draft.message_id == message.pk
    assert draft.reviewed_by_id is draft.reviewed_at is None
    assert Message.objects.count() == 1
    assert Message.objects.get().content == message.content
    assert Conversation.objects.get().updated_at == conversation.updated_at
    factory, workflow = fake_workflow
    factory.assert_called_once()
    workflow.run.assert_called_once_with(
        DraftGenerationRequest(message.content), history=(), on_stage=ANY
    )


def test_body_can_be_omitted_and_sequential_replay_does_not_build_provider(
    message, agent_user, monkeypatch, fake_workflow
):
    client, headers = signed_session(agent_user)
    url = analysis_url(message)
    queued = client.post(url, **headers)
    monkeypatch.delenv("OPENAI_API_KEY")
    queued_replay = client.post(url, {}, format="json", **headers)
    assert queued_replay.status_code == 202
    assert queued_replay["Location"] == queued["Location"]
    assert AnalysisJob.objects.count() == 1
    fake_workflow[0].assert_not_called()
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-secret")
    first = process_job_response(client, queued)
    monkeypatch.delenv("OPENAI_API_KEY")
    repeated = client.post(url, {}, format="json", **headers)
    assert repeated.status_code == 200
    assert repeated.json() == {"analysis": first.json()["analysis"], "draft": None}
    assert AIAnalysis.objects.count() == DraftResponse.objects.count() == 1
    factory, workflow = fake_workflow
    factory.assert_called_once()
    workflow.run.assert_called_once()


def test_legacy_analysis_does_not_expose_existing_draft(
    message, agent_user, fake_workflow
):
    legacy = AIAnalysis.objects.create(
        message=message,
        category=AnalysisCategory.SHIPPING,
        sentiment=Sentiment.NEUTRAL,
        urgency=Urgency.NORMAL,
        confidence=0.5,
        reason=PRIVATE,
        model_name="legacy-model",
    )
    DraftResponse.objects.create(message=message, content=PRIVATE)
    client, headers = signed_session(agent_user)
    response = client.post(analysis_url(message), **headers)
    assert response.status_code == 200
    assert response.json()["analysis"]["id"] == str(legacy.pk)
    assert response.json()["analysis"]["confidence"] == 0.5
    assert response.json()["analysis"]["detected_language"] is None
    assert response.json()["draft"] is None
    assert PRIVATE not in response.content.decode()
    fake_workflow[0].assert_not_called()


@pytest.mark.parametrize(
    "identity", ["staff", "unassigned", "inactive", "permissions_only"]
)
def test_role_is_required(
    message, django_user_model, support_groups, identity, fake_workflow
):
    user = django_user_model.objects.create_user(
        username="restricted-user",
        is_staff=identity == "staff",
        is_active=identity != "inactive",
    )
    group = support_groups[SUPPORT_AGENT_GROUP]
    if identity == "inactive":
        user.groups.add(group)
    if identity == "permissions_only":
        user.user_permissions.set(group.permissions.all())
    client, headers = signed_session(user)
    response = client.post(analysis_url(message), **headers)
    assert response.status_code == 403
    fake_workflow[0].assert_not_called()
    assert_no_artifacts()


@pytest.mark.parametrize(
    "codename",
    [
        "view_conversation",
        "view_message",
        "add_aianalysis",
        "view_aianalysis",
        "add_draftresponse",
        "view_draftresponse",
    ],
)
def test_revoked_permissions_deny_even_existing_sessions(
    codename, message, agent_user, support_groups, fake_workflow
):
    client, headers = signed_session(agent_user)
    grant = Permission.objects.get(content_type__app_label="support", codename=codename)
    group = support_groups[SUPPORT_AGENT_GROUP]
    assert group.permissions.filter(pk=grant.pk).exists()
    group.permissions.remove(grant)
    url = analysis_url(message)
    assert client.post(url, **headers).status_code == 403
    assert client.options(url).status_code == 403
    assert client.head(url).status_code == 403
    fake_workflow[0].assert_not_called()
    assert_no_artifacts()


def test_anonymous_requests_cannot_enumerate_targets(message, fake_workflow):
    client = APIClient(enforce_csrf_checks=True)
    responses = [
        client.post(
            reverse("support:message-analysis", args=[message.conversation_id, pk])
        )
        for pk in (message.pk, uuid4(), "invalid")
    ]
    assert [response.status_code for response in responses] == [403] * 3
    assert len({response.content for response in responses}) == 1
    fake_workflow[0].assert_not_called()


@pytest.mark.parametrize("headers", [{}, {"HTTP_X_CSRFTOKEN": "bad-token"}])
def test_invalid_csrf_is_rejected(message, agent_user, headers, fake_workflow):
    client, _ = signed_session(agent_user)
    response = client.post(analysis_url(message), {}, format="json", **headers)
    assert response.status_code == 403
    assert "CSRF" in response.json()["detail"]
    fake_workflow[0].assert_not_called()


def test_methods(message, agent_user, fake_workflow):
    client, headers = signed_session(agent_user)
    url = analysis_url(message)
    assert client.get(url).status_code == 405
    assert client.head(url).status_code == 405
    options = client.options(url)
    assert options.status_code == 200
    assert set(options["Allow"].split(", ")) == {"POST", "OPTIONS"}
    for action in ("patch", "put", "delete"):
        assert getattr(client, action)(url, **headers).status_code == 405
    fake_workflow[0].assert_not_called()
    assert_no_artifacts()


@pytest.mark.parametrize(
    "body, content_type, expected",
    [
        ('{"message":"private override"}', "application/json", 400),
        ('{"context":null,"language":"fr","tone":"friendly"}', "application/json", 400),
        ('{"language":null}', "application/json", 400),
        ('{"language":"und"}', "application/json", 400),
        ('{"language":"FR"}', "application/json", 400),
        ('{"language":[]}', "application/json", 400),
        ('{"language":true}', "application/json", 400),
        ("null", "application/json", 400),
        ("[]", "application/json", 400),
        ('""', "application/json", 400),
        ("true", "application/json", 400),
        ("{", "application/json", 400),
        ("{}", "text/plain", 415),
    ],
)
def test_body_rejects_untrusted_values(
    message, agent_user, fake_workflow, body, content_type, expected
):
    client, headers = signed_session(agent_user)
    response = client.generic(
        "POST", analysis_url(message), body, content_type=content_type, **headers
    )
    assert response.status_code == expected
    assert "private override" not in response.content.decode()
    fake_workflow[0].assert_not_called()
    assert_no_artifacts()


def test_missing_malformed_and_cross_conversation_targets_return_same_404(
    message, customer, agent_user, fake_workflow
):
    client, headers = signed_session(agent_user)
    other = Conversation.objects.create(
        customer=customer, subject="Another conversation"
    )
    for args in (
        [message.conversation_id, uuid4()],
        [uuid4(), message.pk],
        [other.pk, message.pk],
        ["invalid", message.pk],
        [message.conversation_id, "invalid"],
    ):
        response = client.post(
            reverse("support:message-analysis", args=args), **headers
        )
        assert response.status_code == 404
        assert response.json() == {"detail": "Not found."}
    fake_workflow[0].assert_not_called()


@pytest.mark.parametrize("denied_model", [Conversation, Message])
def test_object_permissions_precede_inference(
    monkeypatch, message, agent_user, denied_model, fake_workflow
):
    checks = []

    def allow(self, request, view, obj):
        checks.append(type(obj))
        return not isinstance(obj, denied_model)

    monkeypatch.setattr(HasSupportPermissions, "has_object_permission", allow)
    client, headers = signed_session(agent_user)
    assert client.post(analysis_url(message), **headers).status_code == 403
    assert checks == (
        [Conversation] if denied_model is Conversation else [Conversation, Message]
    )
    fake_workflow[0].assert_not_called()


@pytest.mark.parametrize("sender", [MessageSender.AGENT, MessageSender.SYSTEM])
def test_only_customer_messages_are_eligible(
    message, agent_user, sender, fake_workflow
):
    Message.objects.filter(pk=message.pk).update(sender=sender)
    client, headers = signed_session(agent_user)
    assert client.post(analysis_url(message), **headers).status_code == 400
    fake_workflow[0].assert_not_called()
    assert_no_artifacts()


def test_invalid_stored_content_rejected_before_provider(
    message, agent_user, fake_workflow
):
    Message.objects.filter(pk=message.pk).update(content="x" * 10_001)
    client, headers = signed_session(agent_user)
    assert client.post(analysis_url(message), **headers).status_code == 400
    fake_workflow[0].assert_not_called()
    assert_no_artifacts()


@pytest.mark.parametrize(
    "code", [DraftFindingCode.UNSUPPORTED_CLAIM, DraftFindingCode.OFF_TOPIC]
)
def test_withheld_drafts_are_not_returned_or_saved(
    message, agent_user, fake_workflow, code
):
    _, workflow = fake_workflow
    result = workflow.run.return_value
    workflow.run.return_value = replace(
        result,
        safety=replace(result.safety, findings=(DraftSafetyFinding(code, PRIVATE),)),
    )
    client, headers = signed_session(agent_user)
    response = process_job_response(
        client, client.post(analysis_url(message), **headers)
    )
    assert_failed_job(response, "draft_withheld")
    assert PRIVATE not in response.content.decode()
    assert DRAFT_TEXT not in response.content.decode()


@pytest.mark.parametrize(
    "failure",
    [
        WorkflowFailure.INVALID_OUTPUT,
        WorkflowFailure.CONFIGURATION,
        WorkflowFailure.PROVIDER_UNAVAILABLE,
        WorkflowFailure.TIMEOUT,
        WorkflowFailure.INTERNAL,
    ],
)
def test_workflow_errors_have_sanitized_status_and_body(
    message, agent_user, fake_workflow, failure
):
    error = AIWorkflowError(WorkflowStage.DRAFT_SAFETY, failure)
    error.args = (PRIVATE,)
    fake_workflow[1].run.side_effect = error
    client, headers = signed_session(agent_user)
    response = process_job_response(
        client, client.post(analysis_url(message), **headers)
    )
    assert_failed_job(response, failure.value)
    assert PRIVATE not in response.content.decode()
    assert_no_artifacts()


def test_missing_configuration_fails_before_building_provider(
    message, agent_user, monkeypatch, fake_workflow
):
    monkeypatch.delenv("OPENAI_API_KEY")
    client, headers = signed_session(agent_user)
    response = process_job_response(
        client, client.post(analysis_url(message), **headers)
    )
    assert_failed_job(response, "configuration")
    fake_workflow[0].assert_not_called()
    assert_no_artifacts()


@pytest.mark.parametrize("returned_model", [None, PRIVATE + " invalid model"])
def test_model_name_falls_back_to_trusted_configuration(
    message, agent_user, fake_workflow, returned_model
):
    _, workflow = fake_workflow
    result = workflow.run.return_value
    workflow.run.return_value = replace(
        result, classification=replace(result.classification, model=returned_model)
    )
    client, headers = signed_session(agent_user)
    response = process_job_response(
        client, client.post(analysis_url(message), **headers)
    )
    assert response.json()["status"] == "succeeded"
    assert AIAnalysis.objects.get().model_name == "configured-test-model"


def test_missing_passing_draft_is_an_upstream_failure(
    message, agent_user, fake_workflow
):
    _, workflow = fake_workflow
    workflow.run.return_value = replace(workflow.run.return_value, draft=None)
    client, headers = signed_session(agent_user)
    response = process_job_response(
        client, client.post(analysis_url(message), **headers)
    )
    assert_failed_job(response, "invalid_output")


@pytest.mark.parametrize("mutation", ["content", "sender", "created_at", "delete"])
def test_recheck_rejects_changed_or_deleted_target(
    message, agent_user, fake_workflow, mutation
):
    _, workflow = fake_workflow
    url = analysis_url(message)

    def mutate(request, **kwargs):
        target = Message.objects.filter(pk=message.pk)
        if mutation == "delete":
            target.delete()
        elif mutation == "sender":
            target.update(sender=MessageSender.AGENT)
        elif mutation == "created_at":
            target.update(created_at=message.created_at + timedelta(seconds=1))
        else:
            target.update(content="New customer content")
        return workflow.run.return_value

    workflow.run.side_effect = mutate
    client, headers = signed_session(agent_user)
    queued = client.post(url, **headers)
    assert queued.status_code == 202
    assert process_next_analysis_job()
    finished = client.get(queued["Location"])
    if mutation == "delete":
        assert finished.status_code == 404
        assert not AnalysisJob.objects.exists()
    else:
        assert finished.status_code == 200
        assert_failed_job(finished, "target_changed")
    assert_no_artifacts()


def test_draft_write_failure_rolls_back_both_inserts(message, agent_user, monkeypatch):
    original_save = DraftResponse.save

    def fail_after_save(self, **kwargs):
        original_save(self, **kwargs)
        assert AIAnalysis.objects.filter(message=message).exists()
        assert DraftResponse.objects.filter(message=message).exists()
        raise IntegrityError(PRIVATE)

    monkeypatch.setattr(DraftResponse, "save", fail_after_save)
    client, headers = signed_session(agent_user)
    response = process_job_response(
        client, client.post(analysis_url(message), **headers)
    )
    assert_failed_job(response, "internal")
    assert PRIVATE not in response.content.decode()


@pytest.mark.django_db(transaction=True)
def test_concurrent_requests_infer_without_locks_and_save_one_pair(
    message, agent_user, fake_workflow
):
    rendezvous = Barrier(2)
    factory, workflow = fake_workflow

    def infer(request, **kwargs):
        assert not connection.in_atomic_block
        assert AnalysisJob.objects.get().status == "running"
        return workflow.run.return_value

    workflow.run.side_effect = infer
    url = analysis_url(message)

    def send(language):
        try:
            client, headers = signed_session(agent_user)
            rendezvous.wait(timeout=10)
            return client.post(url, {"language": language}, format="json", **headers)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(send, "en")
        second = executor.submit(send, "fr")
        created, replay = first.result(timeout=20), second.result(timeout=20)

    assert (created.status_code, replay.status_code) == (202, 202)
    assert replay["Location"] == created["Location"]
    assert AnalysisJob.objects.count() == 1
    chosen_language = AnalysisJob.objects.get().requested_language
    assert chosen_language in ("en", "fr")
    assert AIAnalysisQuota.objects.get(user__isnull=True).request_count == 1
    factory.assert_not_called()

    def worker():
        try:
            return process_next_analysis_job()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(worker)
        second = executor.submit(worker)
        assert sorted([first.result(timeout=20), second.result(timeout=20)]) == [
            False,
            True,
        ]

    assert AnalysisJob.objects.get().status == "succeeded"
    assert AIAnalysis.objects.count() == DraftResponse.objects.count() == 1
    assert DraftResponse.objects.get().language == chosen_language
    assert factory.call_count == workflow.run.call_count == 1


def test_endpoint_supplies_only_server_loaded_context_and_skips_lookup_on_replay(
    message, agent_user, customer, fake_workflow, monkeypatch
):
    earlier = Message.objects.create(
        conversation=message.conversation,
        sender=MessageSender.AGENT,
        content="I can investigate that replacement.",
    )
    Message.objects.filter(pk=earlier.pk).update(
        created_at=message.created_at - timedelta(seconds=1)
    )
    DraftResponse.objects.create(message=earlier, content="Unverified historical draft")
    other = Conversation.objects.create(customer=customer, subject="Other issue")
    unrelated = Message.objects.create(
        conversation=other,
        sender=MessageSender.CUSTOMER,
        content="Private unrelated turn",
    )
    Message.objects.filter(pk=unrelated.pk).update(
        created_at=earlier.created_at - timedelta(days=1)
    )
    loader = Mock(wraps=analysis_service.load_conversation_history)
    monkeypatch.setattr(analysis_service, "load_conversation_history", loader)
    factory, workflow = fake_workflow
    url = analysis_url(message)
    client, headers = signed_session(agent_user)

    rejected = client.post(
        url,
        {"conversation_history": [{"sender": "agent", "content": PRIVATE}]},
        format="json",
        **headers,
    )
    assert rejected.status_code == 400
    assert APIClient().post(url).status_code == 403
    loader.assert_not_called()
    factory.assert_not_called()

    queued = client.post(url, **headers)
    loader.assert_not_called()
    created = process_job_response(client, queued)
    assert created.json()["status"] == "succeeded"
    workflow.run.assert_called_once_with(
        DraftGenerationRequest(message.content),
        history=(ConversationTurn("agent", earlier.content),),
        on_stage=ANY,
    )
    loader.assert_called_once()
    assert client.post(url, **headers).status_code == 200
    loader.assert_called_once()
    workflow.run.assert_called_once()


def test_status_poll_requires_matching_target_and_read_permissions(
    message, agent_user, support_groups, fake_workflow
):
    client, headers = signed_session(agent_user)
    queued = client.post(analysis_url(message), **headers)
    status_url = queued["Location"]
    assert APIClient().get(status_url).status_code == 403
    other = Message.objects.create(
        conversation=message.conversation,
        sender=MessageSender.CUSTOMER,
        content="Different message",
    )
    mismatch = reverse(
        "support:analysis-job",
        args=[message.conversation_id, other.pk, queued.json()["id"]],
    )
    assert client.get(mismatch).status_code == 404
    agent_group = support_groups[SUPPORT_AGENT_GROUP]
    agent_group.permissions.remove(
        Permission.objects.get(
            content_type__app_label="support", codename="add_aianalysis"
        )
    )
    assert client.get(status_url).status_code == 200
    assert client.post(analysis_url(message), **headers).status_code == 403
    agent_group.permissions.remove(
        Permission.objects.get(
            content_type__app_label="support", codename="view_aianalysis"
        )
    )
    assert client.get(status_url).status_code == 403
    fake_workflow[0].assert_not_called()


def test_expired_job_can_be_resubmitted_without_reinvoking_provider_automatically(
    message, agent_user, fake_workflow
):
    client, headers = signed_session(agent_user)
    queued = client.post(analysis_url(message), **headers)
    AnalysisJob.objects.filter(pk=queued.json()["id"]).update(
        status=AnalysisJobStatus.RUNNING, started_at=timezone.now() - JOB_LEASE
    )
    assert not process_next_analysis_job()
    assert_failed_job(client.get(queued["Location"]), "worker_timeout")
    fake_workflow[0].assert_not_called()

    retried = client.post(analysis_url(message), **headers)
    assert retried.status_code == 202
    assert retried["Location"] != queued["Location"]
    assert process_job_response(client, retried).json()["status"] == "succeeded"
    fake_workflow[1].run.assert_called_once()


@pytest.mark.parametrize("swept", [False, True])
def test_timed_out_worker_cannot_finalize_a_result(
    message, agent_user, fake_workflow, swept
):
    _, workflow = fake_workflow
    client, headers = signed_session(agent_user)
    queued = client.post(analysis_url(message), **headers)

    def complete_after_timeout(request, **kwargs):
        AnalysisJob.objects.filter(pk=queued.json()["id"]).update(
            started_at=timezone.now() - JOB_LEASE
        )
        if swept:
            assert not process_next_analysis_job()
        return workflow.run.return_value

    workflow.run.side_effect = complete_after_timeout
    assert_failed_job(process_job_response(client, queued), "worker_timeout")


def test_resubmission_retires_expired_job_without_worker_sweep(
    message, agent_user, fake_workflow
):
    client, headers = signed_session(agent_user)
    queued = client.post(analysis_url(message), **headers)
    AnalysisJob.objects.filter(pk=queued.json()["id"]).update(
        status=AnalysisJobStatus.RUNNING, started_at=timezone.now() - JOB_LEASE
    )

    retried = client.post(analysis_url(message), **headers)
    assert retried.status_code == 202
    assert retried["Location"] != queued["Location"]
    assert_failed_job(client.get(queued["Location"]), "worker_timeout")
    fake_workflow[0].assert_not_called()


def test_expired_stage_cannot_record_usage_or_start_another_stage(
    message, agent_user, fake_workflow
):
    client, headers = signed_session(agent_user)
    queued = client.post(analysis_url(message), **headers)

    def generate(*args, **kwargs):
        AnalysisJob.objects.filter(pk=queued.json()["id"]).update(
            started_at=timezone.now() - JOB_LEASE
        )
        return LLMResponse(
            '{"language":"en"}',
            "fake",
            "model-for-test",
        )

    client_double = Mock()
    client_double.generate.side_effect = generate
    fake_workflow[0].return_value = AIWorkflow.from_client(client_double)

    assert_failed_job(process_job_response(client, queued), "worker_timeout")
    client_double.generate.assert_called_once()
    assert not AIStageExecution.objects.exists()


@pytest.mark.parametrize("fail_after_first", [False, True])
def test_worker_records_completed_and_failed_execution_metadata(
    message,
    agent_user,
    fake_workflow,
    fail_after_first,
    monkeypatch,
    django_capture_on_commit_callbacks,
):
    events = []
    monkeypatch.setattr(
        "support.analysis_jobs.emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )
    monkeypatch.setattr(
        "support.analysis_usage.emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )

    def provider_response(payload, *, usage=None, request_id=None):
        return LLMResponse(
            json.dumps(payload),
            "fake",
            "model-for-test",
            usage=usage,
            provider_request_id=request_id,
        )

    classifier = provider_response(
        {"category": "shipping", "explanation": PRIVATE},
        usage=LLMUsage(input_tokens=10, output_tokens=0),
        request_id="req_classification",
    )
    sentiment = provider_response(
        {
            "sentiment": "neutral",
            "urgency": "normal",
            "sentiment_explanation": PRIVATE,
            "urgency_explanation": PRIVATE,
        },
        request_id="this is not a normalized identifier",
    )
    draft = provider_response(
        {"draft_text": DRAFT_TEXT, "needs_information": False, "information_needed": []}
    )
    safety = provider_response({"findings": []}, usage=LLMUsage(total_tokens=4))
    client_double = Mock()
    client_double.generate.side_effect = [
        provider_response({"language": "en"}),
        classifier,
        LLMTimeoutError(PRIVATE, retryable=True) if fail_after_first else sentiment,
        draft,
        safety,
    ]
    fake_workflow[0].return_value = AIWorkflow.from_client(client_double)
    client, headers = signed_session(agent_user)
    with django_capture_on_commit_callbacks(execute=True):
        queued = client.post(analysis_url(message), **headers)
        assert not AIStageExecution.objects.exists()
        result = process_job_response(client, queued)

    event_names = [event for event, _fields in events]
    assert "analysis.job.queued" in event_names
    assert "analysis.job.started" in event_names
    assert (
        "analysis.job.failed" if fail_after_first else "analysis.job.succeeded"
    ) in event_names
    assert "ai.workflow.stage.completed" in event_names
    assert ("ai.workflow.stage.failed" in event_names) is fail_after_first
    assert PRIVATE not in repr(events)

    executions = list(
        AIStageExecution.objects.filter(job_id=queued.json()["id"]).order_by("id")
    )
    assert executions[0].stage == "language_detection"
    first = executions[1]
    assert first.stage == "classification"
    assert first.prompt_version == "classification-v1"
    assert first.provider == "fake"
    assert first.model_name == "model-for-test"
    assert first.provider_request_id == "req_classification"
    assert (first.input_tokens, first.output_tokens, first.total_tokens) == (
        10,
        0,
        None,
    )
    assert first.duration_ms >= 0 and first.recorded_at is not None
    assert first.error_code is None
    assert PRIVATE not in str(list(AIStageExecution.objects.values()))
    assert "executions" not in result.json()
    assert "req_classification" not in result.content.decode()
    second = executions[2]
    assert second.provider_request_id is None
    assert second.input_tokens is second.output_tokens is second.total_tokens is None
    if fail_after_first:
        assert_failed_job(result, "timeout")
        assert [stage.stage for stage in executions] == [
            "language_detection",
            "classification",
            "sentiment_urgency",
        ]
        assert second.error_code == "timeout"
        assert second.retryable is True
    else:
        assert result.json()["status"] == "succeeded"
        assert [stage.stage for stage in executions] == [
            "language_detection",
            "classification",
            "sentiment_urgency",
            "draft_generation",
            "draft_safety",
        ]
        assert executions[-1].total_tokens == 4
        assert all(stage.error_code is None for stage in executions)


@pytest.mark.django_db(transaction=True)
def test_language_migration_preserves_existing_results_and_queued_budget(
    message, agent_user, fake_workflow, monkeypatch
):
    other = Message.objects.create(
        conversation=message.conversation,
        sender=MessageSender.CUSTOMER,
        content="Another customer message.",
    )
    previous = [("support", "0009_customeraccountlink_supportorder")]
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    executor.migrate(previous)
    try:
        old = executor.loader.project_state(previous).apps
        draft = old.get_model("support", "DraftResponse").objects.create(
            message_id=message.pk, content="An existing draft."
        )
        analysis = old.get_model("support", "AIAnalysis").objects.create(
            message_id=other.pk,
            category="shipping",
            sentiment="neutral",
            urgency="normal",
            model_name="legacy-model",
        )
        job = old.get_model("support", "AnalysisJob").objects.create(
            message_id=message.pk,
            conversation_id=message.conversation_id,
            requested_by_id=agent_user.pk,
        )
    finally:
        MigrationExecutor(connection).migrate(latest)

    assert DraftResponse.objects.get(pk=draft.pk).language is None
    assert AIAnalysis.objects.get(pk=analysis.pk).detected_language is None
    assert AnalysisJob.objects.get(pk=job.pk).requested_language == "legacy"
    monkeypatch.setenv("AI_DRAFT_DEFAULT_LANGUAGE", "fr")
    assert process_next_analysis_job()
    fake_workflow[1].detect_reply_language.assert_not_called()
    persisted = AnalysisJob.objects.get(pk=job.pk)
    assert persisted.status == "succeeded"
    assert persisted.analysis.detected_language is None
    assert persisted.draft.language == "en"


def test_invalid_worker_language_fails_before_claim(message, agent_user, monkeypatch):
    client, headers = signed_session(agent_user)
    queued = client.post(analysis_url(message), **headers)
    monkeypatch.setenv("AI_DRAFT_DEFAULT_LANGUAGE", "und")
    with pytest.raises(CommandError, match="AI_DRAFT_DEFAULT_LANGUAGE"):
        call_command("run_analysis_worker", once=True)
    assert client.get(queued["Location"]).json()["status"] == "queued"


def test_message_list_restores_latest_analysis_only_for_result_readers(
    agent_client, message, django_user_model, support_groups
):
    now = timezone.now()
    AnalysisJob.objects.create(
        message=message,
        conversation=message.conversation,
        status=AnalysisJobStatus.FAILED,
        started_at=now,
        finished_at=now,
        error_code="timeout",
    )
    latest = AnalysisJob.objects.create(
        message=message, conversation=message.conversation
    )
    url = reverse("support:conversation-messages", args=[message.conversation_id])
    assert agent_client.get(url).json()["results"][0]["analysis_job_id"] == str(
        latest.pk
    )
    reader = django_user_model.objects.create_user(username="message-reader")
    group = support_groups[SUPPORT_AGENT_GROUP]
    reader.groups.add(group)
    group.permissions.set(
        Permission.objects.filter(
            content_type__app_label="support",
            codename__in=["view_conversation", "view_message"],
        )
    )
    agent_client.force_authenticate(user=reader)
    response = agent_client.get(url)
    assert response.status_code == 200
    assert "analysis_job_id" not in response.json()["results"][0]
