"""Low-cardinality operational summaries from existing support records."""

from django.conf import settings
from django.db.models import Avg, Count, Max, Q, Sum
from django.utils import timezone

from ai.workflow.errors import WorkflowStage

from .analysis_jobs import JOB_LEASE
from .models import AIAnalysisQuota, AIStageExecution, AnalysisJob, AnalysisJobStatus


def monitoring_snapshot(*, now=None) -> dict:
    now = now or timezone.now()
    queued = AnalysisJob.objects.filter(status=AnalysisJobStatus.QUEUED)
    oldest_queued = (
        queued.order_by("created_at").values_list("created_at", flat=True).first()
    )
    known_statuses = tuple(AnalysisJobStatus.values)
    status_counts = {
        item["status"]: item["count"]
        for item in AnalysisJob.objects.filter(status__in=known_statuses)
        .values("status")
        .annotate(count=Count("id"))
    }
    unknown_status_count = AnalysisJob.objects.exclude(
        status__in=known_statuses
    ).count()
    stale_running = AnalysisJob.objects.filter(
        status=AnalysisJobStatus.RUNNING,
        started_at__lte=now - JOB_LEASE,
    ).count()

    stages = {}
    stage_names = (
        WorkflowStage.LANGUAGE_DETECTION.value,
        WorkflowStage.CLASSIFICATION.value,
        WorkflowStage.SENTIMENT_URGENCY.value,
        WorkflowStage.DRAFT_GENERATION.value,
        WorkflowStage.DRAFT_SAFETY.value,
    )
    for row in (
        AIStageExecution.objects.filter(stage__in=stage_names)
        .values("stage")
        .annotate(
            executions=Count("id"),
            failures=Count("id", filter=Q(error_code__isnull=False)),
            average_duration_ms=Avg("duration_ms"),
            maximum_duration_ms=Max("duration_ms"),
            input_tokens_reported=Count("input_tokens"),
            input_tokens_sum=Sum("input_tokens"),
            output_tokens_reported=Count("output_tokens"),
            output_tokens_sum=Sum("output_tokens"),
            total_tokens_reported=Count("total_tokens"),
            total_tokens_sum=Sum("total_tokens"),
        )
        .order_by("stage")
    ):
        stages[row["stage"]] = {
            "executions": row["executions"],
            "failures": row["failures"],
            "duration_ms": {
                "average": round(row["average_duration_ms"], 2)
                if row["average_duration_ms"] is not None
                else None,
                "maximum": row["maximum_duration_ms"],
            },
            "usage": {
                name: {
                    "reported_count": row[f"{name}_reported"],
                    "unknown_count": row["executions"] - row[f"{name}_reported"],
                    "reported_sum": row[f"{name}_sum"]
                    if row[f"{name}_reported"]
                    else None,
                }
                for name in ("input_tokens", "output_tokens", "total_tokens")
            },
        }
    unknown_stage_executions = AIStageExecution.objects.exclude(
        stage__in=stage_names
    ).count()

    quota = AIAnalysisQuota.objects.filter(
        user__isnull=True, period_start=now.date()
    ).first()
    return {
        "schema_version": 1,
        "generated_at": now.isoformat(),
        "analysis_jobs": {
            "by_status": status_counts,
            "unknown_status_count": unknown_status_count,
            "queue_depth": status_counts.get(AnalysisJobStatus.QUEUED, 0),
            "oldest_queued_age_seconds": max(
                0, int((now - oldest_queued).total_seconds())
            )
            if oldest_queued is not None
            else None,
            "stale_running": stale_running,
            "worker_process_liveness": "not_measured",
        },
        "ai_stage_executions": {
            "by_stage": stages,
            "unknown_stage_count": unknown_stage_executions,
        },
        "configured_limits": {
            "requests_per_user_per_minute": settings.AI_ANALYSIS_RATE_LIMIT_PER_MINUTE,
            "requests_per_user_per_day": settings.AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY,
            "requests_per_day": settings.AI_ANALYSIS_MAX_REQUESTS_PER_DAY,
            "reserved_output_tokens_per_day": settings.AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY,
        },
        "global_quota": {
            "utc_date": now.date().isoformat(),
            "accepted_requests": quota.request_count if quota else 0,
            "reserved_output_tokens": quota.output_tokens_reserved if quota else 0,
        },
    }
