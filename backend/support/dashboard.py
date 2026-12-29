"""Aggregate dashboard metrics from recorded workspace events."""

from datetime import UTC, timedelta

from django.db.models import Avg, Count, F, Q
from django.utils import timezone

from .models import (
    AnalysisJob,
    AnalysisJobStatus,
    Conversation,
    ConversationStatus,
    DraftResponse,
    DraftStatus,
)


def _duration(average: timedelta | None, samples: int) -> dict:
    return {
        "average_seconds": round(average.total_seconds(), 3)
        if average is not None
        else None,
        "samples": samples,
    }


def support_dashboard(*, now=None) -> dict:
    end = (now or timezone.now()).astimezone(UTC)
    start = end - timedelta(days=30)
    conversations = Conversation.objects.aggregate(
        created=Count("pk", filter=Q(created_at__gte=start, created_at__lt=end)),
        **{
            state: Count("pk", filter=Q(status=state))
            for state in ConversationStatus.values
        },
    )

    measured_processing = Q(
        started_at__isnull=False, finished_at__gte=F("started_at")
    ) & ~Q(error_code="worker_timeout")
    jobs = AnalysisJob.objects.filter(
        finished_at__gte=start,
        finished_at__lt=end,
        status__in=(AnalysisJobStatus.SUCCEEDED, AnalysisJobStatus.FAILED),
    ).aggregate(
        succeeded=Count("pk", filter=Q(status=AnalysisJobStatus.SUCCEEDED)),
        failed=Count("pk", filter=Q(status=AnalysisJobStatus.FAILED)),
        draft_withheld=Count(
            "pk", filter=Q(status=AnalysisJobStatus.FAILED, error_code="draft_withheld")
        ),
        average=Avg(F("finished_at") - F("started_at"), filter=measured_processing),
        samples=Count("pk", filter=measured_processing),
    )

    measured_review = Q(reviewed_at__gte=F("created_at"))
    drafts = DraftResponse.objects.filter(
        reviewed_at__gte=start,
        reviewed_at__lt=end,
        status__in=(DraftStatus.APPROVED, DraftStatus.REJECTED),
    ).aggregate(
        approved=Count("pk", filter=Q(status=DraftStatus.APPROVED)),
        rejected=Count("pk", filter=Q(status=DraftStatus.REJECTED)),
        average=Avg(F("reviewed_at") - F("created_at"), filter=measured_review),
        samples=Count("pk", filter=measured_review),
    )

    return {
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "conversations": conversations,
        "analysis": {
            "succeeded": jobs["succeeded"],
            "failed": jobs["failed"],
            "draft_withheld": jobs["draft_withheld"],
            "processing_time": _duration(jobs["average"], jobs["samples"]),
        },
        "drafts": {
            "approved": drafts["approved"],
            "rejected": drafts["rejected"],
            "review_time": _duration(drafts["average"], drafts["samples"]),
        },
    }
