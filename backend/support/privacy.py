"""Workspace-local privacy operations. The caller must open a consistent transaction."""

import hashlib
import json
from contextlib import contextmanager
from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connections
from django.db.models import CharField, F, Q
from django.db.models.fields.json import KT
from django.db.models.functions import Cast
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, PermissionDenied

from accounts.roles import support_role
from config.workspace import workspace_atomic, workspace_database

from . import models as m


class PrivacyConflict(APIException):
    status_code = 409
    default_detail = "The reviewed scope has changed. Request a new preview."


@contextmanager
def privacy_transaction():
    connection = connections[workspace_database()]
    with workspace_atomic():
        # A single snapshot covers subject evidence, permissions, policy and all
        # dependent rows. PostgreSQL rejects incompatible concurrent writes.
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        yield


def authorize(user, permission):
    if not user.is_authenticated:
        raise PermissionDenied()
    actor = get_user_model().objects.filter(pk=user.pk, is_active=True).first()
    if (
        actor is None
        or support_role(actor) is None
        or not actor.has_perm("support." + permission)
    ):
        raise PermissionDenied()
    return actor


def current_policy():
    policy = m.PrivacyPolicy.objects.filter(pk=1).first()
    if policy is None:
        raise PrivacyConflict("This workspace has no approved privacy policy.")
    return policy


def operation_result(op):
    result = {
        "operation_id": op.pk,
        "action": op.action,
        "status": op.status,
        "policy_version": op.policy_version,
        "counts": op.counts,
        "created_at": op.created_at,
        "finished_at": op.finished_at,
    }
    if op.action.endswith("_erasure"):
        result["requires_review"] = [
            "backup_expiry_and_restore",
            "provider_and_delivered_copies",
            "mixed_or_unattributed_content",
        ]
        if op.action == "customer_erasure":
            result["requires_review"].append("external_order_connector_records")
    return result


def snapshot_time():
    with connections[workspace_database()].cursor() as cursor:
        cursor.execute("SELECT transaction_timestamp()")
        return cursor.fetchone()[0]


def _customer(pk):
    try:
        return m.Customer.objects.get(pk=pk)
    except m.Customer.DoesNotExist:
        raise NotFound() from None


def export_customer(actor, customer_id, case_id):
    started_at = timezone.now()
    policy = current_policy()
    customer = _customer(customer_id)
    # An audience-bound reply may live in a visitor's separate conversation.
    # A verified link created later does not establish ownership of its history.
    own = Q(message__conversation__customer=customer, audience_customer_id__isnull=True)
    delivered = Q(
        direction="outbound",
        delivery_status__in=("sent", "delivered"),
        message__sender="agent",
    )
    inbound = Q(
        direction="inbound", delivery_status="received", message__sender="customer"
    )
    messages = (
        m.ChannelMessage.objects.filter(
            (own | Q(audience_customer_id=customer.pk)) & (delivered | inbound)
        )
        .order_by("message__created_at", "pk")
        .values(
            "channel",
            "direction",
            created_at=F("message__created_at"),
            content=F("message__content"),
        )
    )
    categories = {
        "profile": [{"name": customer.name, "email": customer.email}],
        "orders": customer.orders.order_by("pk").values(
            "reference", "status", "status_as_of"
        ),
        "messages": messages,
        "feedback": m.CustomerFeedback.objects.filter(
            invitation__conversation__customer=customer
        )
        .order_by("pk")
        .values("rating", "comment", "submitted_at"),
    }
    data = {}
    size = 0
    for category, rows in categories.items():
        data[category] = []
        iterator = rows.iterator(chunk_size=100) if hasattr(rows, "iterator") else rows
        for row in iterator:
            size += len(json.dumps(row, cls=DjangoJSONEncoder).encode())
            if size > 8_000_000 or len(data[category]) >= 10_000:
                raise PrivacyConflict(
                    "Export exceeds the synchronous limit. Route this case to an operator."
                )
            data[category].append(row)
    op = m.PrivacyOperation.objects.create(
        actor_id=actor.pk,
        case_id=case_id,
        policy_version=policy.version,
        action="customer_export",
        status="completed",
        created_at=started_at,
        finished_at=timezone.now(),
        counts={key: len(rows) for key, rows in data.items()},
    )
    return {
        **operation_result(op),
        "format_version": 1,
        "snapshot_at": snapshot_time(),
        "omissions": [
            "staff_only_and_unverified_history",
            "credentials",
            "shared_documents",
            "external_copies",
            "external_order_connector_records",
        ],
        "data": data,
    }


def customer_scope(pk):
    customer = _customer(pk)
    conversations = m.Conversation.objects.filter(customer=customer)
    msgs = m.Message.objects.filter(conversation__in=conversations)
    events = m.ChannelMessage.objects.filter(message__in=msgs)
    links = m.CustomerAccountLink.objects.filter(customer=customer)
    sessions = m.ChatSession.objects.filter(conversation__in=conversations)
    if (
        m.ChatSession.objects.filter(
            Q(verified_link__in=links) | Q(proof_link__in=links)
        )
        .exclude(conversation__in=conversations)
        .filter(conversation__isnull=False)
        .exists()
        or m.ChannelMessage.objects.filter(audience_customer_id=pk)
        .exclude(message__in=msgs)
        .exists()
        or events.exclude(
            Q(audience_customer_id=None) | Q(audience_customer_id=pk)
        ).exists()
        or sessions.exclude(Q(verified_link=None) | Q(verified_link__in=links)).exists()
    ):
        raise PrivacyConflict(
            "This case includes a mixed-identity transcript and requires scoped manual review."
        )
    sessions = m.ChatSession.objects.filter(
        Q(conversation__in=conversations)
        | Q(verified_link__in=links)
        | Q(proof_link__in=links)
    )
    analysis = m.AnalysisJob.objects.filter(conversation__in=conversations)
    summaries = m.ConversationSummary.objects.filter(conversation__in=conversations)
    replies = m.ChatReplyJob.objects.filter(session__in=sessions)
    if (
        analysis.filter(status="running").exists()
        or summaries.filter(job_status="running").exists()
        or replies.filter(status="running").exists()
        or events.filter(delivery_status__in=("sending", "uncertain")).exists()
    ):
        raise PrivacyConflict(
            "A worker or unresolved delivery is active. Reconcile it before erasure."
        )
    admissions = m.AIUsageAdmission.objects.filter(
        Q(id__in=analysis.values("id"))
        | Q(id__in=summaries.values("request_id"))
        | Q(id__in=replies.values("source__message_id"))
    )
    deliveries = m.EmailDelivery.objects.filter(event__in=events)
    audits = m.AutomationAudit.objects.alias(
        ticket_ref=KT("details__conversation_id"),
        job_ref=KT("details__job_id"),
        delivery_ref=KT("details__delivery_id"),
    ).filter(
        Q(ticket_ref__in=conversations.values_list(Cast("pk", CharField())))
        | Q(job_ref__in=analysis.values_list(Cast("pk", CharField())))
        | Q(delivery_ref__in=deliveries.values_list(Cast("pk", CharField())))
    )
    return {
        "customer": m.Customer.objects.filter(pk=pk),
        "orders": customer.orders.all(),
        "identity_links": links,
        "sessions": sessions,
        "conversations": conversations,
        "messages": msgs,
        "events": events,
        "deliveries": deliveries,
        "automation_audits": audits,
        "ticket_events": m.TicketEvent.objects.filter(conversation__in=conversations),
        "feedback_invitations": m.FeedbackInvitation.objects.filter(
            conversation__in=conversations
        ),
        "feedback": m.CustomerFeedback.objects.filter(
            invitation__conversation__in=conversations
        ),
        "analyses": m.AIAnalysis.objects.filter(message__in=msgs),
        "drafts": m.DraftResponse.objects.filter(message__in=msgs),
        "analysis_jobs": analysis,
        "summaries": summaries,
        "chat_jobs": replies,
        "stages": m.AIStageExecution.objects.filter(job__in=analysis),
        "usage_admissions": admissions,
        "usage_attempts": m.AIUsageAttempt.objects.filter(admission__in=admissions),
    }


def document_scope(pk):
    docs = m.KnowledgeDocument.objects.filter(pk=pk)
    if not docs.exists():
        raise NotFound()
    passages = m.KnowledgePassage.objects.filter(document_id=pk)
    return {
        "documents": docs,
        "passages": passages,
        "embeddings": m.KnowledgePassageEmbedding.objects.filter(passage__in=passages),
    }


def reviewed_scope(kind, pk):
    scope = customer_scope(pk) if kind == "customer" else document_scope(pk)
    digest = hashlib.sha256()
    counts = {}
    total = 0
    for category, rows in scope.items():
        counts[category] = 0
        digest.update(category.encode())
        for row in rows.order_by("pk").values().iterator(chunk_size=100):
            encoded = json.dumps(row, sort_keys=True, cls=DjangoJSONEncoder).encode()
            total += len(encoded)
            if total > 32_000_000:
                raise PrivacyConflict(
                    "Scope exceeds the online erasure limit. Route this case to an operator."
                )
            digest.update(encoded)
            counts[category] += 1
    return scope, counts, digest.hexdigest()


def preview(actor, kind, pk, case_id):
    policy = current_policy()
    if str(pk) in policy.exceptions.get(kind, []):
        raise PrivacyConflict(
            "The workspace policy has an active exception for this target."
        )
    _, counts, digest = reviewed_scope(kind, pk)
    return m.PrivacyOperation.objects.create(
        actor_id=actor.pk,
        case_id=case_id,
        action=kind + "_erasure",
        status="preview",
        target_id=pk,
        policy_version=policy.version,
        counts=counts,
        scope_digest=digest,
    )


def _preserve_usage(scope):
    # Retain daily accounting with fresh random admission IDs. No mapping is stored.
    for old in list(scope["usage_admissions"]):
        replacement = m.AIUsageAdmission.objects.create(
            id=uuid4(), operation=old.operation, admitted_at=old.admitted_at
        )
        old.attempts.update(admission=replacement)
        old.delete()


def erase_customer(scope):
    emails = scope["events"].filter(channel="email", direction="inbound")
    list(
        m.EmailMailbox.objects.select_for_update()
        .filter(recipient__in=emails.values("channel_account"))
        .order_by("pk")
    )
    m.ErasedEmailEvent.objects.bulk_create(
        [
            m.ErasedEmailEvent(fingerprint=m.ErasedEmailEvent.key(mailbox, event))
            for mailbox, event in emails.values_list("channel_account", "external_id")
        ],
        ignore_conflicts=True,
    )
    for audit in scope["automation_audits"]:
        for key in ("conversation_id", "job_id", "delivery_id"):
            audit.details.pop(key, None)
        audit.save(update_fields=["details"])
    # Old jobs can predate attempt-level metering. Preserve attributable stage sums.
    legacy = (
        scope["stages"]
        .exclude(
            job_id__in=scope["usage_admissions"]
            .filter(attempts__isnull=False)
            .values("id")
        )
        .exclude(stage__in=("request", "configuration"))
    )
    for job_id in legacy.order_by().values_list("job_id", flat=True).distinct():
        stages = legacy.filter(job_id=job_id).order_by("pk")
        anonymous = m.AIUsageAdmission.objects.create(
            id=uuid4(),
            operation="analysis",
            admitted_at=stages[0].recorded_at,
            counts_as_admission=False,
        )
        for stage in stages:
            m.AIUsageAttempt.objects.create(
                admission=anonymous,
                provider=stage.provider or "",
                model_name=stage.model_name,
                observed_at=stage.recorded_at,
                completed=True,
                input_tokens=stage.input_tokens,
                output_tokens=stage.output_tokens,
                total_tokens=stage.total_tokens,
            )
    _preserve_usage(scope)
    scope["sessions"].delete()
    scope["conversations"].delete()
    scope["orders"].delete()
    scope["customer"].delete()


def execute(actor, op_id):
    op = (
        m.PrivacyOperation.objects.select_for_update()
        .filter(
            pk=op_id,
            actor_id=actor.pk,
            action__in=("document_erasure", "customer_erasure"),
        )
        .first()
    )
    if op is None:
        raise NotFound()
    if op.status == "local_completed":
        return op
    if op.status != "preview":
        raise PrivacyConflict()
    policy = current_policy()
    if (
        op.policy_version != policy.version
        or op.created_at < timezone.now() - timedelta(hours=1)
    ):
        raise PrivacyConflict()
    kind = op.action.split("_")[0]
    scope, _, digest = reviewed_scope(kind, op.target_id)
    if digest != op.scope_digest:
        raise PrivacyConflict()
    if kind == "customer":
        erase_customer(scope)
    else:
        scope["documents"].delete()
    m.PrivacyRecoveryRecord.objects.create(
        operation_id=op.pk, target_id=op.target_id, kind=kind
    )
    m.PrivacyOperation.objects.filter(
        action=op.action, target_id=op.target_id, status="preview"
    ).exclude(pk=op.pk).update(
        status="superseded", target_id=None, scope_digest="", finished_at=timezone.now()
    )
    op.status = "local_completed"
    op.target_id = None
    op.scope_digest = ""
    op.finished_at = timezone.now()
    op.save(update_fields=["status", "target_id", "scope_digest", "finished_at"])
    return op
