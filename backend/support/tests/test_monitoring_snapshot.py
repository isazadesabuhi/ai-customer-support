from datetime import timedelta

import pytest
from django.utils import timezone

from support.analysis_jobs import JOB_LEASE
from support.models import (
    AIAnalysisQuota,
    AIStageExecution,
    AnalysisJob,
    AnalysisJobStatus,
    Message,
    MessageSender,
)
from support.monitoring import monitoring_snapshot

from . import postgres_model_tests

pytestmark = postgres_model_tests


@pytest.mark.django_db
def test_snapshot_aggregates_jobs_stages_unknown_usage_and_global_quota(
    message, agent_user
):
    now = timezone.now()
    queued = AnalysisJob.objects.create(
        message=message,
        conversation_id=message.conversation_id,
        requested_by=agent_user,
    )
    running_message = Message.objects.create(
        conversation=message.conversation,
        sender=MessageSender.CUSTOMER,
        content="A separate monitoring test message",
    )
    AnalysisJob.objects.create(
        message=running_message,
        conversation_id=message.conversation_id,
        requested_by=agent_user,
        status=AnalysisJobStatus.RUNNING,
        started_at=now - JOB_LEASE - timedelta(seconds=5),
    )
    AIStageExecution.objects.create(
        job=queued,
        stage="classification",
        duration_ms=40,
        input_tokens=None,
        output_tokens=None,
        total_tokens=None,
    )
    AIStageExecution.objects.create(
        job=queued,
        stage="sentiment_urgency",
        duration_ms=60,
        input_tokens=0,
        output_tokens=3,
        total_tokens=3,
        error_code="provider_unavailable",
    )
    AIAnalysisQuota.objects.create(
        user=None,
        period_start=now.date(),
        request_count=2,
        output_tokens_reserved=9_840,
    )

    snapshot = monitoring_snapshot(now=now)

    assert snapshot["analysis_jobs"]["by_status"] == {"queued": 1, "running": 1}
    assert snapshot["analysis_jobs"]["queue_depth"] == 1
    assert snapshot["analysis_jobs"]["stale_running"] == 1
    assert snapshot["analysis_jobs"]["worker_process_liveness"] == "not_measured"
    assert snapshot["ai_stage_executions"]["by_stage"]["classification"]["usage"][
        "input_tokens"
    ] == {"reported_count": 0, "unknown_count": 1, "reported_sum": None}
    assert snapshot["ai_stage_executions"]["by_stage"]["sentiment_urgency"]["usage"][
        "input_tokens"
    ] == {"reported_count": 1, "unknown_count": 0, "reported_sum": 0}
    assert (
        snapshot["ai_stage_executions"]["by_stage"]["sentiment_urgency"]["failures"]
        == 1
    )
    assert snapshot["global_quota"]["accepted_requests"] == 2
    assert snapshot["global_quota"]["reserved_output_tokens"] == 9_840
    assert snapshot["configured_limits"]["requests_per_user_per_day"] > 0
    serialized = str(snapshot)
    assert "user_id" not in serialized
    assert "requested_by" not in serialized
    assert str(message.pk) not in str(snapshot)
