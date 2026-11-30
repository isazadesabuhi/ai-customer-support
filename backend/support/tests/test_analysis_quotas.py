from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from unittest.mock import Mock

import pytest
from django.contrib.auth.models import Permission
from django.db import IntegrityError, connections
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_AGENT_GROUP
from ai.configuration import output_budget_configuration
from ai.workflow.budget import max_analysis_output_reservation
from support.analysis_limits import reserve_analysis_quota
from support.models import AIAnalysisQuota, AnalysisJob, Message, MessageSender

from . import postgres_model_tests

pytestmark = postgres_model_tests


@pytest.fixture
def inference_mock(monkeypatch):
    from support import analysis_jobs

    inference = Mock()
    monkeypatch.setattr(analysis_jobs, "infer_message_analysis", inference)
    return inference


def _analysis_url(message):
    return reverse(
        "support:message-analysis", args=[message.conversation_id, message.pk]
    )


def _csrf_client(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    token = client.get(reverse("accounts:csrf")).json()["csrfToken"]
    return client, {"HTTP_X_CSRFTOKEN": token}


def _other_message(message, *, content="Second customer issue"):
    return Message.objects.create(
        conversation=message.conversation,
        sender=MessageSender.CUSTOMER,
        content=content,
    )


def _reservation():
    retries, output_limit = output_budget_configuration()
    return max_analysis_output_reservation(output_limit, retries)


@pytest.mark.django_db(transaction=True)
@override_settings(
    AI_ANALYSIS_RATE_LIMIT_PER_MINUTE=1,
    AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY=10,
    AI_ANALYSIS_MAX_REQUESTS_PER_DAY=10,
    AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY=100_000,
)
def test_per_user_rate_limit_blocks_new_job_but_allows_dedup_and_polling(
    message, agent_user, inference_mock, monkeypatch
):
    events = []
    monkeypatch.setattr(
        "support.views.emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )
    monkeypatch.setattr(
        "support.analysis_jobs.emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )
    client, headers = _csrf_client(agent_user)
    first = client.post(_analysis_url(message), **headers)
    duplicate = client.post(_analysis_url(message), **headers)
    second_message = _other_message(message)
    rejected = client.post(_analysis_url(second_message), **headers)

    assert first.status_code == duplicate.status_code == 202
    assert first["Location"] == duplicate["Location"]
    assert any(event == "analysis.job.reused" for event, _fields in events)
    assert rejected.status_code == 429
    assert events[-1][0] == "analysis.admission.rejected"
    assert events[-1][1]["quota_type"] == "analysis_rate_limit_exceeded"
    assert events[-1][1]["retry_after_seconds"] == int(rejected["Retry-After"])
    assert rejected.json() == {
        "code": "analysis_rate_limit_exceeded",
        "detail": "Analysis capacity has been reached. Retry later.",
    }
    assert int(rejected["Retry-After"]) >= 1
    assert client.get(first["Location"]).status_code == 200
    assert AnalysisJob.objects.count() == 1
    inference_mock.assert_not_called()
    global_quota = AIAnalysisQuota.objects.get(user__isnull=True)
    user_quota = AIAnalysisQuota.objects.get(user=agent_user)
    assert global_quota.request_count == user_quota.request_count == 1
    assert global_quota.output_tokens_reserved == _reservation()
    assert user_quota.minute_request_count == 1


@pytest.mark.django_db(transaction=True)
@override_settings(
    AI_ANALYSIS_RATE_LIMIT_PER_MINUTE=20,
    AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY=20,
    AI_ANALYSIS_MAX_REQUESTS_PER_DAY=1,
    AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY=100_000,
)
def test_global_daily_request_budget_is_shared_across_users(
    message, agent_user, django_user_model, support_groups, inference_mock
):
    second_user = django_user_model.objects.create_user(username="second-agent")
    second_user.groups.add(support_groups[SUPPORT_AGENT_GROUP])
    second_message = _other_message(message)
    first_client, first_headers = _csrf_client(agent_user)
    second_client, second_headers = _csrf_client(second_user)

    accepted = first_client.post(_analysis_url(message), **first_headers)
    rejected = second_client.post(_analysis_url(second_message), **second_headers)

    assert accepted.status_code == 202
    assert rejected.status_code == 429
    assert rejected.json()["code"] == "analysis_budget_exhausted"
    assert int(rejected["Retry-After"]) > 60
    assert AnalysisJob.objects.count() == 1
    assert AIAnalysisQuota.objects.filter(user__isnull=True).get().request_count == 1
    inference_mock.assert_not_called()


@pytest.mark.django_db(transaction=True)
@override_settings(
    AI_ANALYSIS_RATE_LIMIT_PER_MINUTE=20,
    AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY=1,
    AI_ANALYSIS_MAX_REQUESTS_PER_DAY=20,
)
def test_output_budget_reserves_all_attempts_before_job_creation(
    message, agent_user, monkeypatch, inference_mock
):
    monkeypatch.setenv("LLM_MAX_RETRIES", "3")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "200")
    reservation = max_analysis_output_reservation(200, 3)
    with override_settings(AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY=reservation - 1):
        client, headers = _csrf_client(agent_user)
        rejected = client.post(_analysis_url(message), **headers)

    assert rejected.status_code == 429
    assert rejected.json()["code"] == "analysis_budget_exhausted"
    assert not AnalysisJob.objects.exists()
    assert not AIAnalysisQuota.objects.exists()
    inference_mock.assert_not_called()


@pytest.mark.django_db(transaction=True)
@override_settings(
    AI_ANALYSIS_RATE_LIMIT_PER_MINUTE=20,
    AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY=1,
    AI_ANALYSIS_MAX_REQUESTS_PER_DAY=20,
    AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY=100_000,
)
def test_daily_user_budget_applies_even_without_provider_usage_metadata(
    message, agent_user, django_user_model, support_groups, inference_mock
):
    second_user = django_user_model.objects.create_user(username="limited-agent")
    second_user.groups.add(support_groups[SUPPORT_AGENT_GROUP])
    user_request = reserve_analysis_quota(second_user)
    assert user_request == _reservation()
    second_message = _other_message(message)
    client, headers = _csrf_client(second_user)

    rejected = client.post(_analysis_url(second_message), **headers)

    assert rejected.status_code == 429
    assert rejected.json()["code"] == "analysis_budget_exhausted"
    assert not AnalysisJob.objects.exists()
    inference_mock.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_quota_rolls_over_at_utc_day_boundary(agent_user):
    first_day = datetime(2026, 11, 30, 23, 59, tzinfo=UTC)
    second_day = first_day + timedelta(minutes=2)
    reserve_analysis_quota(agent_user, now=first_day)
    reserve_analysis_quota(agent_user, now=second_day)

    assert AIAnalysisQuota.objects.filter(user=agent_user).count() == 2
    assert list(
        AIAnalysisQuota.objects.filter(user=agent_user)
        .order_by("period_start")
        .values_list("request_count", flat=True)
    ) == [1, 1]


@pytest.mark.django_db(transaction=True)
@override_settings(
    AI_ANALYSIS_RATE_LIMIT_PER_MINUTE=20,
    AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY=20,
    AI_ANALYSIS_MAX_REQUESTS_PER_DAY=1,
    AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY=100_000,
)
def test_concurrent_submissions_cannot_exceed_global_request_budget(
    message, agent_user, django_user_model, support_groups, inference_mock
):
    second_user = django_user_model.objects.create_user(username="concurrent-agent")
    second_user.groups.add(support_groups[SUPPORT_AGENT_GROUP])
    second_message = _other_message(message)
    barrier = Barrier(2)

    def submit(user, target):
        try:
            client, headers = _csrf_client(user)
            barrier.wait(timeout=10)
            return client.post(_analysis_url(target), **headers)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = [
            executor.submit(submit, agent_user, message),
            executor.submit(submit, second_user, second_message),
        ]
        results = [future.result(timeout=20) for future in responses]

    assert sorted(response.status_code for response in results) == [202, 429]
    assert AnalysisJob.objects.count() == 1
    global_quota = AIAnalysisQuota.objects.get(user__isnull=True)
    assert global_quota.request_count == 1
    assert global_quota.output_tokens_reserved == _reservation()
    inference_mock.assert_not_called()


@pytest.mark.django_db(transaction=True)
@override_settings(
    AI_ANALYSIS_RATE_LIMIT_PER_MINUTE=1,
    AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY=20,
    AI_ANALYSIS_MAX_REQUESTS_PER_DAY=20,
    AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY=100_000,
)
def test_concurrent_first_submissions_cannot_exceed_user_minute_limit(
    message, agent_user, inference_mock
):
    second_message = _other_message(message)
    barrier = Barrier(2)

    def submit(target):
        try:
            client, headers = _csrf_client(agent_user)
            barrier.wait(timeout=10)
            return client.post(_analysis_url(target), **headers)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(submit, target) for target in (message, second_message)
        ]
        results = [future.result(timeout=20) for future in futures]

    assert sorted(response.status_code for response in results) == [202, 429]
    assert AnalysisJob.objects.count() == 1
    global_quota = AIAnalysisQuota.objects.get(user__isnull=True)
    user_quota = AIAnalysisQuota.objects.get(user=agent_user)
    assert global_quota.request_count == user_quota.request_count == 1
    assert user_quota.minute_request_count == 1
    inference_mock.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_job_insert_failure_rolls_back_request_and_token_reservation(
    message, agent_user, monkeypatch, inference_mock
):
    client, headers = _csrf_client(agent_user)
    client.raise_request_exception = False
    create = AnalysisJob.objects.create

    def fail_after_insert(**kwargs):
        create(**kwargs)
        raise IntegrityError("private database detail")

    monkeypatch.setattr(AnalysisJob.objects, "create", fail_after_insert)
    response = client.post(_analysis_url(message), **headers)

    assert response.status_code == 500
    assert "private database detail" not in response.content.decode()
    assert not AnalysisJob.objects.exists()
    assert not AIAnalysisQuota.objects.exists()
    inference_mock.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_invalid_retry_configuration_fails_closed_without_job(
    message, agent_user, monkeypatch, inference_mock
):
    monkeypatch.setenv("LLM_MAX_RETRIES", "4")
    client, headers = _csrf_client(agent_user)
    response = client.post(_analysis_url(message), **headers)

    assert response.status_code == 503
    assert response.json() == {
        "code": "analysis_limits_unavailable",
        "detail": "Analysis capacity is temporarily unavailable.",
    }
    assert not AnalysisJob.objects.exists()
    assert not AIAnalysisQuota.objects.exists()
    inference_mock.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_permission_denial_does_not_reserve_quota(
    message, agent_user, support_groups, inference_mock
):
    support_groups[SUPPORT_AGENT_GROUP].permissions.remove(
        Permission.objects.get(
            content_type__app_label="support", codename="add_aianalysis"
        )
    )
    client, headers = _csrf_client(agent_user)

    assert client.post(_analysis_url(message), **headers).status_code == 403
    assert not AIAnalysisQuota.objects.exists()
    assert not AnalysisJob.objects.exists()
    inference_mock.assert_not_called()
