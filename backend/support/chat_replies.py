import re
from dataclasses import dataclass, field
from datetime import UTC, timedelta
from uuid import UUID, uuid4

from django.db import DatabaseError
from django.db.models import Q
from django.utils import timezone

from ai.draft_generation import DraftGenerationRequest
from ai.draft_safety import DraftSafetyOutcome
from ai.knowledge_evidence import EvidencePassage, KnowledgeEvidence
from ai.workflow import AIWorkflowError, get_ai_workflow
from config.chat_surface import chat_surface_enabled
from config.workspace import workspace_atomic

from .channels import queue_channel_reply
from .chat_sessions import reserve_reply_ai, verified_chat_customer
from .chat_settings import chat_language, supported_chat_languages
from .company_usage import meter_job
from .customer_lookup import PostgresOrderSource
from .document_search import MAX_SEARCH_CHARACTERS, rank_document_passages
from .document_vectors_v1 import term_counts
from .models import (
    ORDER_REFERENCE_MAX_LENGTH,
    AnalysisCategory,
    ChatReplyJob,
    ChatSession,
    ChatWidget,
    Conversation,
    ConversationStatus,
    DeliveryStatus,
    KnowledgeDocument,
    KnowledgePassage,
    KnowledgePublication,
    Message,
    MessageSender,
    OrderStatus,
)
from .semantic_knowledge import (
    MAX_SEMANTIC_CANDIDATES,
    hybrid_rank,
    rank_semantic_passages,
)

REPLY_LEASE = timedelta(minutes=5)
REPLY_MAX_AGE = timedelta(minutes=10)
ROUTINE_CATEGORIES = {
    AnalysisCategory.SHIPPING,
    AnalysisCategory.REFUND,
    AnalysisCategory.PRODUCT,
    AnalysisCategory.GENERAL,
}
ORDER_REQUEST = re.compile(
    rf"(?:order|commande) ([A-Za-z0-9][A-Za-z0-9_-]{{0,{ORDER_REFERENCE_MAX_LENGTH - 1}}})",
    re.IGNORECASE | re.ASCII,
)
FALLBACKS = {
    "en": "I couldn’t confirm an answer from the available information. Please contact support for help.",
    "fr": "Je n’ai pas pu confirmer une réponse avec les informations disponibles. Contactez l’assistance.",
}
ORDER_STATUS = {
    "en": {
        "processing": "processing",
        "shipped": "shipped",
        "delivered": "delivered",
        "cancelled": "cancelled",
    },
    "fr": {
        "processing": "en cours de traitement",
        "shipped": "expédiée",
        "delivered": "livrée",
        "cancelled": "annulée",
    },
}


@dataclass(frozen=True, slots=True)
class Reply:
    outcome: str
    content: str = field(repr=False)
    evidence: KnowledgeEvidence = ()
    customer_id: UUID | None = None


def _fallback(language):
    return Reply("fallback", FALLBACKS[language])


def _public_evidence(content):
    question = content[:MAX_SEARCH_CHARACTERS]
    terms = term_counts(question)
    if not terms:
        return ()
    lexical = rank_document_passages(terms, chatbot_only=True, limit=3)
    documents = list(
        KnowledgeDocument.objects.filter(
            publication=KnowledgePublication.CHATBOT_APPROVED
        )
        .order_by("pk")
        .values_list("pk", flat=True)[: MAX_SEMANTIC_CANDIDATES + 1]
    )
    semantic = (
        rank_semantic_passages(
            question, document_ids=documents, limit=3, chatbot_only=True
        )
        if 0 < len(documents) <= MAX_SEMANTIC_CANDIDATES
        else []
    )
    return tuple(
        EvidencePassage(match["document_id"], match["position"], match["text"][:1500])
        for match in hybrid_rank(lexical, semantic, limit=3)
        if match["text"].strip()
    )


def _current_sources(evidence):
    docs = dict(
        KnowledgeDocument.objects.select_for_update()
        .filter(
            pk__in={passage.document_id for passage in evidence},
            publication=KnowledgePublication.CHATBOT_APPROVED,
        )
        .order_by("pk")
        .values_list("pk", "filename")
    )
    sources = []
    for passage in evidence:
        if passage.document_id not in docs:
            return []
        text = (
            KnowledgePassage.objects.filter(
                document_id=passage.document_id,
                position=passage.position,
            )
            .values_list("text", flat=True)
            .first()
        )
        if text is None or not text.startswith(passage.text):
            return []
        label = f"{docs[passage.document_id]} · {passage.position}"
        if label not in sources:
            sources.append(label)
    return sources


def _order_reply(session, language, reference):
    customer_id = verified_chat_customer(session)
    if customer_id is None:
        return _fallback(language)
    try:
        order = PostgresOrderSource().lookup(
            customer_id=customer_id, reference=reference
        )
    except DatabaseError:
        return _fallback(language)
    if (
        order is None
        or order.customer_id != customer_id
        or order.reference != reference
        or order.status not in OrderStatus.values
        or not timezone.is_aware(order.status_as_of)
    ):
        return _fallback(language)
    status = ORDER_STATUS[language][order.status]
    updated = order.status_as_of.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
    content = (
        f"Commande {reference} : {status}. Mise à jour : {updated}."
        if language == "fr"
        else f"Order {reference}: {status}. Last updated {updated}."
    )
    return Reply("order", content, customer_id=customer_id)


def _answer(session, content, *, allow_ai):
    widget = session.widget
    language = chat_language(session, widget)
    if order := ORDER_REQUEST.fullmatch(content):
        return _order_reply(session, language, order[1]), language
    if not allow_ai:
        return _fallback(language), language
    try:
        evidence = _public_evidence(content)
        if not evidence:
            return _fallback(language), language
        workflow = get_ai_workflow()
        if session.language not in supported_chat_languages(widget):
            detected = workflow.detect_reply_language(content)
            if detected in supported_chat_languages(widget):
                language = detected
        result = workflow.run(
            DraftGenerationRequest(
                content,
                language=language,
                evidence=evidence,
                context="Only answer routine public questions supported by the approved passages. If facts are missing, ask for human support.",
            )
        )
        if (
            result.classification.category in ROUTINE_CATEGORIES
            and result.outcome is DraftSafetyOutcome.PASS
            and result.draft is not None
            and not result.draft.needs_information
        ):
            return Reply("knowledge", result.draft.draft_text, evidence), language
    except AIWorkflowError:
        pass
    return _fallback(language), language


def _can_answer(session, widget, now):
    return (
        widget.enabled
        and session.access_revision == widget.access_revision
        and widget.automated_replies
        and not session.handoff_requested_at
        and not session.human_started_at
        and session.origin in widget.allowed_origins
        and not session.revoked_at
        and session.expires_at > now
        and session.conversation_id is not None
        and session.conversation.status
        in {ConversationStatus.OPEN, ConversationStatus.PENDING}
    )


@workspace_atomic
def _claim_reply():
    now = timezone.now()
    job = (
        ChatReplyJob.objects.select_for_update(skip_locked=True)
        .filter(
            Q(status="queued") | Q(status="running", started_at__lte=now - REPLY_LEASE),
        )
        .order_by("created_at", "pk")
        .first()
    )
    if job is None:
        return None, False
    use_fallback = job.status == "running" or job.created_at < now - REPLY_MAX_AGE
    job.status = "running"
    job.claim = uuid4()
    job.started_at = now
    if job.ai_budget_reserved is None:
        job.ai_budget_reserved = not use_fallback and reserve_reply_ai(job.source, now)
    job.save(update_fields=["status", "claim", "started_at", "ai_budget_reserved"])
    return job, use_fallback


@workspace_atomic
def _finish_reply(claimed, reply, language):
    session = (
        ChatSession.objects.select_for_update().filter(pk=claimed.session_id).first()
    )
    if session is None:
        return
    job = (
        ChatReplyJob.objects.select_for_update()
        .filter(
            pk=claimed.pk,
            status="running",
            claim=claimed.claim,
        )
        .first()
    )
    if job is None:
        return
    widget = ChatWidget.objects.select_for_update().get(pk=session.widget_id)
    if session.conversation_id:
        session.conversation = Conversation.objects.select_for_update().get(
            pk=session.conversation_id
        )
    sources = []
    if reply is not None and _can_answer(session, widget, timezone.now()):
        if (
            reply.customer_id is not None
            and reply.customer_id != verified_chat_customer(session)
        ):
            reply = _fallback(language)
        if reply.evidence:
            sources = _current_sources(reply.evidence)
            if not sources:
                reply = _fallback(language)
        message = Message.objects.create(
            conversation_id=session.conversation_id,
            sender=MessageSender.AGENT,
            content=reply.content,
        )
        event = queue_channel_reply(message.pk)
        event.delivery_status = DeliveryStatus.SENT
        event.audience_customer_id = reply.customer_id
        event.public_sources = sources
        event.save(
            update_fields=["delivery_status", "audience_customer_id", "public_sources"]
        )
        Conversation.objects.filter(pk=session.conversation_id).update(
            updated_at=timezone.now()
        )
        job.response = event
        job.status = "completed"
        job.outcome = reply.outcome
    else:
        job.status = "skipped"
        job.outcome = "unavailable"
    job.save(update_fields=["response", "status", "outcome"])


def process_next_chat_reply():
    if not chat_surface_enabled():
        return False
    job, use_fallback = _claim_reply()
    if job is None:
        return False
    session = job.session
    language = chat_language(session, session.widget)
    reply = None
    if _can_answer(session, session.widget, timezone.now()):
        if use_fallback:
            reply = _fallback(language)
        elif job.ai_budget_reserved:
            with meter_job(job.source.message_id, "chat_reply", job.created_at):
                reply, language = _answer(
                    session, job.source.message.content, allow_ai=True
                )
        else:
            reply, language = _answer(
                session, job.source.message.content, allow_ai=False
            )
    _finish_reply(job, reply, language)
    return True
