from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, OperationalError, connections
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_MANAGER_GROUP
from ai.metering import begin_attempt
from ai.schemas import LLMUsage
from support.analysis_jobs import enqueue_analysis
from support.analysis_limits import AnalysisLimitExceeded
from support.company_usage import admit_usage, meter_job, usage_report
from support.conversation_summaries import enqueue_conversation_summary
from support.models import AIAnalysisQuota, AIUsageAdmission, AIUsageAttempt

from . import postgres_model_tests
from .test_analysis_quotas import _reservation

pytestmark = postgres_model_tests
URL = "/api/auth/ai-usage/"


def test_price_schedule_unknowns_replay_and_midnight():
    now = timezone.now()
    day = now.date()
    tomorrow = day + timedelta(days=1)
    with patch("django.utils.timezone.now", return_value=now - timedelta(days=1)):
        call_command(
            "configure_ai_usage", "price", "fake", "priced", str(day), "2", "8"
        )
    key = uuid4()
    with meter_job(key, "analysis", now - timedelta(days=1)):
        finish = begin_attempt("fake", "priced")
        finish(None, None, LLMUsage(1000, 500, None))
        finish(None, None, LLMUsage(999, 999, 999))
        begin_attempt("fake", "priced")(None, None, LLMUsage(0, None, 7))
        begin_attempt("fake", "unpriced")(None, None, LLMUsage(total_tokens=0))
        begin_attempt("fake", "priced")  # Interrupted before delivery was confirmed.
    admit_usage(uuid4(), "summary", now)
    call_command(
        "configure_ai_usage", "price", "fake", "priced", str(tomorrow), "20", "80"
    )
    result = usage_report(day)
    total = result["total"]
    assert total["observations"] == 4 and total["unfinished_attempts"] == 1
    assert total["input_tokens"] == {"known": 1000, "reported": 2}
    assert total["output_tokens"] == {"known": 500, "reported": 1}
    assert total["total_tokens"] == {"known": 7, "reported": 2}
    assert Decimal(total["estimated_usd"]) == Decimal("0.006")
    assert (
        total["priced_input_observations"],
        total["priced_output_observations"],
    ) == (2, 1)
    assert result["operations"]["summary"]["admissions_without_attempts"] == 1
    assert result["operations"]["analysis"]["admissions"] == 0
    assert usage_report(tomorrow)["total"]["estimated_usd"] is None
    for rate in ("-1", "NaN", "Infinity"):
        with pytest.raises(CommandError):
            call_command(
                "configure_ai_usage",
                "price",
                "fake",
                "unused",
                str(tomorrow),
                rate,
                "8",
            )
    for start in (day, tomorrow):
        with pytest.raises(CommandError):
            call_command(
                "configure_ai_usage", "price", "fake", "priced", str(start), "10", "20"
            )


def test_legacy_stage_only_counted_without_attempt_ledger(message, agent_user):
    from support.models import AIStageExecution

    job = enqueue_analysis(message, requested_by=agent_user)
    AIStageExecution.objects.create(
        job=job, stage="classification", duration_ms=1, output_tokens=7
    )
    today = timezone.now().date()
    assert usage_report(today)["total"]["output_tokens"] == {"known": 7, "reported": 1}
    with meter_job(job.pk, "analysis", job.created_at):
        begin_attempt("fake", "model")(None, None, LLMUsage(output_tokens=9))
    assert usage_report(today)["total"]["output_tokens"] == {"known": 9, "reported": 1}


def test_manager_only_validation_and_unavailability(
    agent_user, support_groups, monkeypatch
):
    client = APIClient()
    assert client.get(URL).status_code == 403
    client.force_login(agent_user)
    assert client.get(URL).status_code == 403
    agent_user.groups.set([support_groups[SUPPORT_MANAGER_GROUP]])
    for query in (
        "?date=2026-02-29",
        "?date=20260101",
        "?date=",
        "?date=2026-01-01&date=2026-01-01",
    ):
        assert client.get(URL + query).status_code == 400
    assert client.get(URL).json()["total"]["observations"] == 0
    assert client.post(URL).status_code == 405

    def failed(day):
        raise OperationalError("private connection detail")

    monkeypatch.setattr("accounts.usage_views.usage_report", failed)
    response = client.get(URL)
    assert response.status_code == 503 and "private connection" not in str(
        response.content
    )


def test_summary_exact_fit_rolls_back_with_admission(message, agent_user, monkeypatch):
    from support.models import ConversationSummary

    monkeypatch.setenv("LLM_MAX_RETRIES", "2")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "200")
    call_command("configure_ai_usage", "limit", "600")
    with patch.object(ConversationSummary, "save", side_effect=IntegrityError):
        with pytest.raises(IntegrityError):
            enqueue_conversation_summary(message.conversation, requested_by=agent_user)
    assert not AIUsageAdmission.objects.exists()
    assert not AIAnalysisQuota.objects.exists()
    for _ in range(2):
        assert (
            enqueue_conversation_summary(message.conversation, requested_by=agent_user)[
                "status"
            ]
            == "queued"
        )
    assert AIUsageAdmission.objects.count() == 1
    assert AIAnalysisQuota.objects.get(user=None).output_tokens_reserved == 600


@pytest.mark.django_db(transaction=True)
def test_analysis_and_summary_compete_for_one_workspace_budget(message, agent_user):
    cap = _reservation()
    call_command("configure_ai_usage", "limit", str(cap))
    barrier = Barrier(2)

    def submit(action, target):
        try:
            barrier.wait(timeout=10)
            action(target, requested_by=agent_user)
            return True
        except AnalysisLimitExceeded as error:
            assert error.code == "analysis_budget_exhausted" and error.retry_after > 0
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        analysis = pool.submit(submit, enqueue_analysis, message)
        summary = pool.submit(
            submit, enqueue_conversation_summary, message.conversation
        )
        assert sorted((analysis.result(timeout=20), summary.result(timeout=20))) == [
            False,
            True,
        ]
    assert AIUsageAdmission.objects.count() == 1
    assert not AIUsageAttempt.objects.exists()
    assert 0 < AIAnalysisQuota.objects.get(user=None).output_tokens_reserved <= cap
