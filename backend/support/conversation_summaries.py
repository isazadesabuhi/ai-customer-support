import json
import logging
from dataclasses import dataclass, field
from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db.models.functions import Substr
from django.utils import timezone

from accounts.roles import GENERATE_CONVERSATION_SUMMARY_PERMISSIONS, support_role
from ai.client import get_llm_client
from ai.configuration import LLMConfig
from ai.conversation_summary import (
    SUMMARY_OUTPUT_TOKENS,
    SUMMARY_PROMPT_VERSION,
    SummaryTurn,
    generate_conversation_summary,
)
from ai.errors import (
    LLMConfigurationError,
    LLMError,
    LLMInvalidResponseError,
    LLMTimeoutError,
)
from ai.metering import metered_client
from config.observability import emit_event
from config.workspace import shared_workspace_mode, workspace_atomic

from .analysis_limits import reserve_analysis_quota
from .company_usage import admit_usage, meter_job
from .models import (
    AnalysisJobStatus,
    Conversation,
    ConversationSummary,
    Message,
    MessageSender,
)

MAX_SUMMARY_TURNS = 12
MAX_SUMMARY_CHARACTERS = 8_000
SUMMARY_LEASE = timedelta(minutes=10)
_ACTIVE_STATES = (AnalysisJobStatus.QUEUED, AnalysisJobStatus.RUNNING)
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SummarySource:
    revision: str
    message_ids: tuple[str, ...]
    turns: tuple[SummaryTurn, ...] = field(repr=False)
    incomplete: bool = False


def load_summary_source(conversation_id) -> SummarySource:
    rows = list(
        Message.objects.filter(
            conversation_id=conversation_id,
            sender__in=(MessageSender.CUSTOMER, MessageSender.AGENT),
        )
        .order_by("-created_at", "-id")
        .annotate(excerpt=Substr("content", 1, MAX_SUMMARY_CHARACTERS + 1))
        .values_list("pk", "sender", "excerpt")[: MAX_SUMMARY_TURNS + 1]
    )
    selected = []
    remaining = MAX_SUMMARY_CHARACTERS
    incomplete = False
    for pk, sender, content in rows[:MAX_SUMMARY_TURNS]:
        if selected and len(content) > remaining:
            break
        if len(content) > remaining:
            content = content[:remaining]
            incomplete = True
        selected.append((str(pk), sender, content))
        remaining -= len(content)
    selected.reverse()
    incomplete = incomplete or len(selected) < len(rows)
    revision_data = json.dumps((SUMMARY_PROMPT_VERSION, incomplete, selected))
    return SummarySource(
        sha256(revision_data.encode("utf-8")).hexdigest(),
        tuple(pk for pk, _, _ in selected),
        tuple(
            SummaryTurn(sender=sender, content=content)
            for _, sender, content in selected
        ),
        incomplete,
    )


def _expired(record: ConversationSummary, now) -> bool:
    return record.started_at is not None and record.started_at <= now - SUMMARY_LEASE


def _status_payload(conversation, source, record, now) -> dict:
    payload = {
        "conversation_status": conversation.status,
        "summary": None,
        "error_code": None,
    }
    if not source.turns:
        return {**payload, "status": "empty"}
    if record is None:
        return {**payload, "status": "missing"}
    if record.result is not None and record.source_revision == source.revision:
        return {
            **payload,
            "status": "current",
            "summary": {
                **record.result,
                "generated_at": record.generated_at,
                "source_count": len(record.source_message_ids),
                "source_incomplete": record.source_incomplete,
            },
        }
    if record.job_status in _ACTIVE_STATES and not _expired(record, now):
        return {**payload, "status": record.job_status}
    if record.job_status == AnalysisJobStatus.FAILED or _expired(record, now):
        return {
            **payload,
            "status": "failed",
            "error_code": record.error_code or "worker_timeout",
        }
    return {**payload, "status": "stale"}


def get_conversation_summary(conversation: Conversation) -> dict:
    record = ConversationSummary.objects.filter(conversation_id=conversation.pk).first()
    source = load_summary_source(conversation.pk)
    return _status_payload(conversation, source, record, timezone.now())


@workspace_atomic
def enqueue_conversation_summary(conversation: Conversation, *, requested_by) -> dict:
    # Serialize summary admissions while allowing an analysis job to reference the
    # same conversation as both admissions contend for the shared quota row.
    conversation = Conversation.objects.select_for_update(no_key=True).get(
        pk=conversation.pk
    )
    record = (
        ConversationSummary.objects.select_for_update()
        .filter(conversation_id=conversation.pk)
        .first()
    )
    now = timezone.now()
    source = load_summary_source(conversation.pk)
    payload = _status_payload(conversation, source, record, now)
    if payload["status"] in ("empty", "current", *_ACTIVE_STATES):
        return payload

    reserve_analysis_quota(
        requested_by, now=now, single_stage_cap=SUMMARY_OUTPUT_TOKENS
    )
    record = (
        record if record is not None else ConversationSummary(conversation=conversation)
    )
    record.request_id = uuid4()
    admit_usage(record.request_id, "summary", now)
    record.requested_revision = source.revision
    record.requested_by = requested_by
    record.job_status = AnalysisJobStatus.QUEUED
    record.queued_at = now
    record.started_at = None
    record.error_code = ""
    record.save()
    return _status_payload(conversation, source, record, now)


@workspace_atomic
def _claim_summary() -> ConversationSummary | None:
    record = (
        ConversationSummary.objects.select_for_update(skip_locked=True)
        .filter(job_status=AnalysisJobStatus.QUEUED)
        .order_by("queued_at", "id")
        .first()
    )
    if record is not None:
        record.job_status = AnalysisJobStatus.RUNNING
        record.started_at = timezone.now()
        record.save(update_fields=["job_status", "started_at"])
    return record


def _requester_can_summarize(requested_by_id) -> bool:
    if requested_by_id is None:
        return False
    user = get_user_model().objects.filter(pk=requested_by_id).first()
    return (
        user is not None
        and support_role(user) is not None
        and user.has_perms(GENERATE_CONVERSATION_SUMMARY_PERMISSIONS)
    )


@workspace_atomic
def _finalize_summary(claim, source=None, result=None, *, error_code="") -> None:
    record = (
        ConversationSummary.objects.select_for_update()
        .filter(
            pk=claim.pk,
            request_id=claim.request_id,
            job_status=AnalysisJobStatus.RUNNING,
        )
        .first()
    )
    if record is None or _expired(record, timezone.now()):
        return
    if not error_code:
        if not _requester_can_summarize(record.requested_by_id):
            error_code = "access_changed"
        elif load_summary_source(record.conversation_id).revision != source.revision:
            error_code = "source_changed"
    now = timezone.now()
    if _expired(record, now):
        return
    if error_code:
        record.job_status = AnalysisJobStatus.FAILED
    else:
        record.result = result
        record.generated_at = now
        record.source_revision = source.revision
        record.source_message_ids = list(source.message_ids)
        record.source_incomplete = source.incomplete
        record.prompt_version = SUMMARY_PROMPT_VERSION
        record.job_status = AnalysisJobStatus.SUCCEEDED
    record.error_code = error_code
    record.started_at = None
    record.save(
        update_fields=[
            "result",
            "generated_at",
            "source_revision",
            "source_message_ids",
            "source_incomplete",
            "prompt_version",
            "job_status",
            "error_code",
            "started_at",
        ]
    )


def process_next_summary_job() -> bool:
    if shared_workspace_mode():
        raise ImproperlyConfigured(
            "Summary workers require standalone workspace settings."
        )
    record = _claim_summary()
    if record is None:
        return False
    try:
        if not _requester_can_summarize(record.requested_by_id):
            _finalize_summary(record, error_code="access_changed")
            return True
        source = load_summary_source(record.conversation_id)
        if source.revision != record.requested_revision:
            _finalize_summary(record, error_code="source_changed")
            return True
        if _expired(record, timezone.now()):
            return True
        config = LLMConfig.from_environment()
        with meter_job(record.request_id, "summary", record.queued_at):
            result = generate_conversation_summary(
                metered_client(get_llm_client(config), config),
                source.turns,
                max_output_tokens=config.max_output_tokens,
            )
        _finalize_summary(record, source, result)
        return True
    except LLMConfigurationError:
        error_code = "configuration"
    except LLMTimeoutError:
        error_code = "timeout"
    except LLMInvalidResponseError:
        error_code = "invalid_output"
    except LLMError:
        error_code = "provider_unavailable"
    except Exception as error:
        emit_event(
            logger,
            "summary.job.unexpected_error",
            level=logging.ERROR,
            error_type=type(error).__name__,
        )
        error_code = "internal"
    _finalize_summary(record, error_code=error_code)
    return True
