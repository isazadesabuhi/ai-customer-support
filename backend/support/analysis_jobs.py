import logging
from datetime import timedelta
from functools import partial

from django.db import transaction
from django.utils import timezone

from ai.workflow import AIWorkflowError

from .analysis import (
    AnalysisDraftWithheld,
    AnalysisTargetChanged,
    InvalidAnalysisTarget,
    MessageAnalysisResult,
    infer_message_analysis,
    save_message_analysis,
    validate_analysis_target,
)
from .analysis_usage import record_stage_execution
from .models import AIAnalysis, AnalysisJob, AnalysisJobStatus, Message, MessageSender

logger = logging.getLogger(__name__)
ACTIVE_STATUSES = (AnalysisJobStatus.QUEUED, AnalysisJobStatus.RUNNING)
JOB_LEASE = timedelta(minutes=45)


@transaction.atomic
def enqueue_analysis(message, *, requested_by) -> AnalysisJob | MessageAnalysisResult:
    current = Message.objects.select_for_update().get(
        pk=message.pk, conversation_id=message.conversation_id
    )
    if current.sender != MessageSender.CUSTOMER:
        raise InvalidAnalysisTarget
    existing = AIAnalysis.objects.filter(message=current).first()
    if existing is not None:
        return MessageAnalysisResult(existing)

    validate_analysis_target(current)
    job = AnalysisJob.objects.filter(
        message=current, status__in=ACTIVE_STATUSES
    ).first()
    if job is not None:
        return job
    return AnalysisJob.objects.create(
        message=current,
        conversation_id=current.conversation_id,
        requested_by=requested_by,
    )


@transaction.atomic
def _claim_next_job() -> AnalysisJob | None:
    now = timezone.now()
    expired = AnalysisJob.objects.select_for_update(skip_locked=True).filter(
        status=AnalysisJobStatus.RUNNING, started_at__lte=now - JOB_LEASE
    )
    expired_ids = list(expired.order_by("started_at").values_list("pk", flat=True)[:32])
    AnalysisJob.objects.filter(pk__in=expired_ids).update(
        status=AnalysisJobStatus.FAILED, error_code="worker_timeout", finished_at=now
    )
    job = (
        AnalysisJob.objects.select_for_update(skip_locked=True)
        .filter(status=AnalysisJobStatus.QUEUED)
        .order_by("created_at", "id")
        .first()
    )
    if job is not None:
        job.status = AnalysisJobStatus.RUNNING
        job.started_at = now
        job.save(update_fields=["status", "started_at"])
    return job


def process_next_analysis_job() -> bool:
    """Claim one job, run inference, and finalize it outside the claim transaction."""
    job = _claim_next_job()
    if job is None:
        return False

    try:
        snapshot = job.message
        if snapshot.conversation_id != job.conversation_id:
            raise InvalidAnalysisTarget
        inferred = infer_message_analysis(
            snapshot, on_stage=partial(record_stage_execution, job.pk)
        )
        with transaction.atomic():
            current = Message.objects.select_for_update().get(
                pk=snapshot.pk, conversation_id=snapshot.conversation_id
            )
            running = (
                AnalysisJob.objects.select_for_update()
                .filter(pk=job.pk, status=AnalysisJobStatus.RUNNING)
                .first()
            )
            if running is None:
                return True
            result = save_message_analysis(snapshot, current, inferred)
            running.analysis = result.analysis
            running.draft = result.draft
            running.status = AnalysisJobStatus.SUCCEEDED
            running.finished_at = timezone.now()
            running.save(update_fields=["analysis", "draft", "status", "finished_at"])
        return True
    except AIWorkflowError as exc:
        error_code = exc.failure.value
    except (InvalidAnalysisTarget, Message.DoesNotExist):
        error_code = "invalid_target"
    except AnalysisTargetChanged:
        error_code = "target_changed"
    except AnalysisDraftWithheld:
        error_code = "draft_withheld"
    except Exception as exc:
        logger.error("Analysis job failed (%s).", type(exc).__name__)
        error_code = "internal"

    AnalysisJob.objects.filter(pk=job.pk, status=AnalysisJobStatus.RUNNING).update(
        status=AnalysisJobStatus.FAILED,
        error_code=error_code,
        finished_at=timezone.now(),
    )
    return True
