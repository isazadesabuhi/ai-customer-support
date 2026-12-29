import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import connection, connections
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_AGENT_GROUP
from ai.errors import LLMConnectionError, LLMTimeoutError
from ai.schemas import LLMResponse, LLMUsage
from ai.testing import FakeLLMClient
from support import conversation_summaries as service
from support.models import (
    AIAnalysis,
    AIAnalysisQuota,
    ConversationSummary,
    DraftResponse,
    Message,
)

from . import postgres_model_tests

pytestmark = postgres_model_tests
SUMMARY = {
    "customer_issue": "The customer asks where their order is.",
    "reported_facts": ["The customer says the order has not arrived."],
    "unresolved_questions": ["When will the order arrive?"],
    "recent_actions": ["The agent reports checking the order."],
}


def _session(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    token = client.get(reverse("accounts:csrf")).json()["csrfToken"]
    return client, {"HTTP_X_CSRFTOKEN": token}


def _summary_url(conversation):
    return reverse("support:conversation-summary", args=[conversation.pk])


@pytest.fixture
def fake_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "unused-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("LLM_MAX_RETRIES", "2")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "200")
    fake = FakeLLMClient(
        LLMResponse(json.dumps(SUMMARY), "fake", "test-model", LLMUsage(12, 4, 16))
    )
    factory = Mock(return_value=fake)
    monkeypatch.setattr(service, "get_llm_client", factory)
    return fake, factory


@pytest.mark.django_db(transaction=True)
def test_queue_review_and_refresh_summary(message, agent_user, fake_provider):
    fake, factory = fake_provider
    conversation = message.conversation
    agent_turn = Message.objects.create(
        conversation=conversation, sender="agent", content="I checked the order."
    )
    Message.objects.create(
        conversation=conversation, sender="system", content="Private system detail."
    )
    client, csrf = _session(agent_user)
    url = _summary_url(conversation)

    assert client.get(url).json()["status"] == "missing"
    queued = client.post(url, {}, format="json", **csrf)
    assert queued.status_code == 202
    assert queued.json()["status"] == "queued"
    assert {"private", "no-store"} <= set(queued["Cache-Control"].split(", "))
    assert client.post(url, **csrf).json() == queued.json()
    factory.assert_not_called()
    quota = AIAnalysisQuota.objects.get(user__isnull=True)
    assert quota.request_count == 1 and quota.output_tokens_reserved == 600

    class OutsideTransactionClient:
        def generate(self, *args, **kwargs):
            assert not connection.in_atomic_block
            return fake.generate(*args, **kwargs)

    factory.return_value = OutsideTransactionClient()
    call_command("run_analysis_worker", once=True)
    assert len(fake.calls) == 1
    from support.company_usage import usage_report

    usage = usage_report(timezone.now().date())["operations"]["summary"]
    assert usage["observations"] == usage["admissions"] == 1
    assert usage["total_tokens"] == {"known": 16, "reported": 1}
    assert json.loads(fake.calls[0].messages[1].content) == [
        {"sender": "customer", "content": message.content},
        {"sender": "agent", "content": agent_turn.content},
    ]
    current = client.get(url).json()
    assert current["status"] == "current" and current["error_code"] is None
    assert current["conversation_status"] == "open"
    assert current["summary"] == {
        **SUMMARY,
        "generated_at": current["summary"]["generated_at"],
        "source_count": 2,
        "source_incomplete": False,
    }
    record = ConversationSummary.objects.get()
    assert record.source_message_ids == [str(message.pk), str(agent_turn.pk)]
    assert record.prompt_version == "conversation-summary-v1"
    assert "revision" not in repr(current)
    assert client.post(url, **csrf).json() == current
    quota.refresh_from_db()
    assert quota.request_count == 1

    Message.objects.filter(pk=message.pk).update(content="An updated customer report.")
    stale = client.get(url).json()
    assert stale["status"] == "stale" and stale["summary"] is None
    assert client.post(url, **csrf).status_code == 202
    assert service.process_next_summary_job()
    assert client.get(url).json()["status"] == "current"
    assert len(fake.calls) == 2
    assert not AIAnalysis.objects.exists() and not DraftResponse.objects.exists()
    assert Message.objects.count() == 3


def test_empty_body_permissions_and_csrf(
    conversation, agent_user, support_groups, fake_provider
):
    url = _summary_url(conversation)
    client, csrf = _session(agent_user)
    assert APIClient().get(url).status_code == 403
    assert client.get(url).json()["status"] == "empty"
    assert client.options(url).status_code == 200
    assert client.head(url).status_code == 200
    assert client.post(url, {}, format="json").status_code == 403
    assert (
        client.post(
            url, {"text": "supplied by browser"}, format="json", **csrf
        ).status_code
        == 400
    )
    assert client.post(url, {}, format="json", **csrf).status_code == 409
    assert (
        client.get(
            reverse("support:conversation-summary", args=["invalid"])
        ).status_code
        == 404
    )
    group = support_groups[SUPPORT_AGENT_GROUP]
    group.permissions.remove(
        Permission.objects.get(codename="change_conversationsummary")
    )
    assert client.get(url).status_code == 200
    assert client.post(url, **csrf).status_code == 403
    group.permissions.remove(
        Permission.objects.get(
            codename="view_message", content_type__app_label="support"
        )
    )
    assert client.get(url).status_code == 403
    assert (
        not ConversationSummary.objects.exists()
        and not AIAnalysisQuota.objects.exists()
    )
    fake_provider[1].assert_not_called()


def test_bounded_snapshot_covers_recent_turns_and_truncates_newest(conversation):
    messages = [
        Message.objects.create(
            conversation=conversation, sender="customer", content=f"Turn {index}"
        )
        for index in range(14)
    ]
    bounded = service.load_summary_source(conversation.pk)
    assert bounded.message_ids == tuple(str(message.pk) for message in messages[-12:])
    assert bounded.incomplete
    Message.objects.filter(pk=messages[0].pk).update(content="Outside the window")
    assert service.load_summary_source(conversation.pk).revision == bounded.revision
    Message.objects.filter(pk=messages[-1].pk).update(content="é" * 9_000)
    truncated = service.load_summary_source(conversation.pk)
    assert truncated.turns == ({"sender": "customer", "content": "é" * 8_000},)
    assert truncated.incomplete
    assert truncated.revision != bounded.revision


@override_settings(AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY=599)
def test_summary_reuses_shared_output_limits(message, agent_user, fake_provider):
    client, csrf = _session(agent_user)
    response = client.post(_summary_url(message.conversation), **csrf)
    assert response.status_code == 429
    assert response.json()["code"] == "analysis_budget_exhausted"
    assert "Retry-After" in response
    assert not ConversationSummary.objects.exists()
    assert not AIAnalysisQuota.objects.exists()
    fake_provider[1].assert_not_called()


@pytest.mark.parametrize(
    ("outcome", "code"),
    [
        (LLMTimeoutError("private details"), "timeout"),
        (LLMConnectionError("private details"), "provider_unavailable"),
        (LLMResponse('{"private": "details"}', "fake", "test-model"), "invalid_output"),
    ],
)
def test_provider_failures_are_safe_and_retryable(
    message, agent_user, fake_provider, outcome, code
):
    fake, factory = fake_provider
    factory.return_value = FakeLLMClient(outcome)
    client, csrf = _session(agent_user)
    url = _summary_url(message.conversation)
    assert client.post(url, **csrf).status_code == 202
    assert service.process_next_summary_job()
    failed = client.get(url).json()
    assert failed["status"] == "failed" and failed["error_code"] == code
    assert failed["summary"] is None and "private" not in repr(failed)
    assert ConversationSummary.objects.get().result is None
    factory.return_value = fake
    assert client.post(url, **csrf).status_code == 202
    assert service.process_next_summary_job()
    assert client.get(url).json()["status"] == "current"


@pytest.mark.parametrize(
    "change", ["before", "edit", "delete", "revoke", "revoke_before"]
)
def test_changed_source_or_requester_prevents_publication(
    message, agent_user, fake_provider, change
):
    fake, factory = fake_provider
    client, csrf = _session(agent_user)
    url = _summary_url(message.conversation)
    assert client.post(url, **csrf).status_code == 202
    permission = Permission.objects.get(codename="change_conversationsummary")
    group = agent_user.groups.get()

    class ChangingClient:
        def generate(self, *args, **kwargs):
            if change == "revoke":
                group.permissions.remove(permission)
            elif change == "edit":
                Message.objects.filter(pk=message.pk).update(
                    content="Another question."
                )
            elif change == "delete":
                Message.objects.filter(pk=message.pk).delete()
            return fake.generate(*args, **kwargs)

    if change == "before":
        Message.objects.filter(pk=message.pk).update(content="Another question.")
    if change == "revoke_before":
        group.permissions.remove(permission)
    factory.return_value = ChangingClient()
    assert service.process_next_summary_job()
    record = ConversationSummary.objects.get()
    assert record.result is None
    assert record.job_status == "failed"
    assert record.error_code == (
        "access_changed" if change.startswith("revoke") else "source_changed"
    )
    assert factory.call_count == (0 if "before" in change else 1)


@pytest.mark.django_db(transaction=True)
def test_concurrent_submission_reserves_once_and_expired_worker_cannot_publish(
    message, agent_user, fake_provider
):
    barrier = Barrier(2)
    url = _summary_url(message.conversation)

    def submit():
        try:
            client, csrf = _session(agent_user)
            barrier.wait(timeout=10)
            return client.post(url, **csrf)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = [pool.submit(submit) for _ in range(2)]
        assert [response.result(timeout=20).status_code for response in responses] == [
            202,
            202,
        ]

    assert AIAnalysisQuota.objects.get(user__isnull=True).request_count == 1
    claim = service._claim_summary()
    assert service._claim_summary() is None
    client, csrf = _session(agent_user)
    assert client.get(url).json()["status"] == "running"
    ConversationSummary.objects.update(
        started_at=timezone.now() - service.SUMMARY_LEASE
    )
    assert client.get(url).json()["error_code"] == "worker_timeout"
    assert client.post(url, **csrf).status_code == 202
    assert ConversationSummary.objects.get().request_id != claim.request_id
    assert service.process_next_summary_job()
    current = client.get(url).json()
    assert current["status"] == "current"
    source = service.load_summary_source(message.conversation_id)
    service._finalize_summary(
        claim, source, {**SUMMARY, "customer_issue": "Old worker."}
    )
    assert client.get(url).json() == current
