import logging
from datetime import datetime, timedelta
from functools import partial
from uuid import UUID

from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from ai.errors import LLMConfigurationError
from ai.workflow import AIWorkflowError, StageExecution
from config.observability import emit_event, reset_job_id, set_job_id
from config.workspace import (
    shared_workspace_mode,
    workspace_atomic,
    workspace_on_commit,
)

from .analysis import (
    AnalysisDraftWithheld,
    AnalysisTargetChanged,
    InvalidAnalysisTarget,
    MessageAnalysisResult,
    infer_message_analysis,
    save_message_analysis,
    validate_analysis_target,
)
from .analysis_limits import reserve_analysis_quota
from .analysis_usage import record_stage_execution
from .automation_actor import automatic_actor_is_current
from .automation_rules import apply_analysis_rules, current_policy
from .company_usage import admit_usage, meter_job
from .draft_knowledge import draft_evidence_still_eligible, retrieve_draft_evidence
from .models import AIAnalysis, AnalysisJob, AnalysisJobStatus, Message, MessageSender

logger = logging.getLogger(__name__)
ACTIVE_STATUSES = (AnalysisJobStatus.QUEUED, AnalysisJobStatus.RUNNING)
JOB_LEASE = timedelta(minutes=45)


def _fail_job(job: AnalysisJob, code: str, now: datetime) -> None:
    job.status = AnalysisJobStatus.FAILED
    job.error_code = code
    job.finished_at = now
    job.save(update_fields=["status", "error_code", "finished_at"])
    event = (
        "analysis.job.expired" if code == "worker_timeout" else "analysis.job.failed"
    )
    workspace_on_commit(
        lambda job_id=str(job.pk), error_code=code, event_name=event: emit_event(
            logger,
            event_name,
            level=logging.WARNING,
            job_id=job_id,
            error_code=error_code,
        )
    )


def _expire_if_due(job: AnalysisJob, now: datetime) -> bool:
    if job.started_at is None or job.started_at > now - JOB_LEASE:
        return False
    _fail_job(job, "worker_timeout", now)
    return True


def _lock_live_job(job_id: UUID) -> AnalysisJob | None:
    job = (
        AnalysisJob.objects.select_for_update()
        .filter(pk=job_id, status=AnalysisJobStatus.RUNNING)
        .first()
    )
    if job is None or _expire_if_due(job, timezone.now()):
        return None
    if job.automatic and not (
        automatic_actor_is_current(job) and current_policy().analyze_inbound
    ):
        _fail_job(job, "configuration", timezone.now())
        return None
    return job


def _observe_stage(job_id: UUID, event: StageExecution) -> None:
    with workspace_atomic():
        if _lock_live_job(job_id) is not None:
            record_stage_execution(job_id, event)
            return
    # Exit the transaction before aborting so the expired state is committed.
    raise RuntimeError("Analysis job is no longer running within its lease.")


@workspace_atomic
def enqueue_analysis(
    message, *, requested_by, requested_language: str | None = None, automatic=False
) -> AnalysisJob | MessageAnalysisResult:
    current = Message.objects.select_for_update().get(
        pk=message.pk, conversation_id=message.conversation_id
    )
    if current.sender != MessageSender.CUSTOMER:
        raise InvalidAnalysisTarget
    existing = AIAnalysis.objects.filter(message=current).first()
    if existing is not None:
        return MessageAnalysisResult(existing)

    validate_analysis_target(current)
    job = (
        AnalysisJob.objects.select_for_update()
        .filter(message=current, status__in=ACTIVE_STATUSES)
        .first()
    )
    if job is not None and not _expire_if_due(job, timezone.now()):
        workspace_on_commit(
            lambda job_id=str(job.pk): emit_event(
                logger, "analysis.job.reused", job_id=job_id
            )
        )
        return job
    admitted_at = timezone.now()
    reserve_analysis_quota(requested_by, now=admitted_at)
    job = AnalysisJob.objects.create(
        message=current,
        conversation_id=current.conversation_id,
        requested_by=requested_by,
        requested_language=requested_language,
        automatic=automatic,
    )
    admit_usage(job.pk, "analysis", admitted_at)
    workspace_on_commit(
        lambda job_id=str(job.pk): emit_event(
            logger, "analysis.job.queued", job_id=job_id
        )
    )
    return job


@workspace_atomic
def _claim_next_job() -> AnalysisJob | None:
    now = timezone.now()
    expired = AnalysisJob.objects.select_for_update(skip_locked=True).filter(
        status=AnalysisJobStatus.RUNNING, started_at__lte=now - JOB_LEASE
    )
    expired_ids = list(expired.order_by("started_at").values_list("pk", flat=True)[:32])
    AnalysisJob.objects.filter(pk__in=expired_ids).update(
        status=AnalysisJobStatus.FAILED, error_code="worker_timeout", finished_at=now
    )
    if expired_ids:
        workspace_on_commit(
            lambda count=len(expired_ids): emit_event(
                logger,
                "analysis.jobs.expired_sweep",
                level=logging.WARNING,
                expired_count=count,
            )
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
    if shared_workspace_mode():
        raise ImproperlyConfigured(
            "Analysis workers require standalone workspace settings."
        )
    job = _claim_next_job()
    if job is None:
        return False

    token = set_job_id(job.pk)
    try:
        with meter_job(job.pk, "analysis", job.created_at):
            return _process_claimed_job(job)
    finally:
        reset_job_id(token)


def _process_claimed_job(job: AnalysisJob) -> bool:
    emit_event(logger, "analysis.job.started", job_id=str(job.pk))

    try:
        snapshot = job.message
        if snapshot.conversation_id != job.conversation_id:
            raise InvalidAnalysisTarget
        validate_analysis_target(snapshot)
        with workspace_atomic():
            if _lock_live_job(job.pk) is None:
                return True
        include_draft = not job.automatic or current_policy().draft_automatically
        evidence = (
            retrieve_draft_evidence(snapshot.content, job.requested_by_id)
            if include_draft
            else ()
        )
        with workspace_atomic():
            if _lock_live_job(job.pk) is None:
                return True
        inferred = infer_message_analysis(
            snapshot,
            on_stage=partial(_observe_stage, job.pk),
            evidence=evidence,
            requested_language=job.requested_language,
            **({"include_draft": False} if not include_draft else {}),
        )
        with workspace_atomic():
            current = Message.objects.select_for_update().get(
                pk=snapshot.pk, conversation_id=snapshot.conversation_id
            )
            running = _lock_live_job(job.pk)
            if running is None:
                return True
            policy = current_policy() if running.automatic else None
            if policy is not None and not policy.analyze_inbound:
                _fail_job(running, "configuration", timezone.now())
                return True
            save_draft = include_draft and (
                policy is None or policy.draft_automatically
            )
            if evidence and save_draft:
                eligible = draft_evidence_still_eligible(
                    evidence, running.requested_by_id
                )
                now = timezone.now()
                if _expire_if_due(running, now):
                    return True
                if not eligible:
                    _fail_job(running, "internal", now)
                    return True
            result = save_message_analysis(
                snapshot,
                current,
                inferred,
                evidence=evidence,
                include_draft=save_draft,
            )
            if policy is not None:
                apply_analysis_rules(policy, running, result)
            running.analysis = result.analysis
            running.draft = result.draft
            running.status = AnalysisJobStatus.SUCCEEDED
            running.finished_at = timezone.now()
            running.save(update_fields=["analysis", "draft", "status", "finished_at"])
        emit_event(logger, "analysis.job.succeeded", job_id=str(job.pk))
        return True
    except AIWorkflowError as exc:
        error_code = exc.failure.value
    except LLMConfigurationError:
        error_code = "configuration"
    except (InvalidAnalysisTarget, Message.DoesNotExist):
        error_code = "invalid_target"
    except AnalysisTargetChanged:
        error_code = "target_changed"
    except AnalysisDraftWithheld:
        error_code = "draft_withheld"
    except Exception as exc:
        emit_event(
            logger,
            "analysis.job.unexpected_error",
            level=logging.ERROR,
            job_id=str(job.pk),
            error_type=type(exc).__name__,
        )
        error_code = "internal"

    with workspace_atomic():
        running = _lock_live_job(job.pk)
        if running is not None:
            _fail_job(running, error_code, timezone.now())
    return True
