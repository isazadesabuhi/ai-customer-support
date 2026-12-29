import re
from datetime import timedelta
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from uuid import UUID

from django.db.models import F, Q
from django.utils import timezone

from accounts.roles import SUPPORT_GROUPS
from config.workspace import workspace_atomic

from .analysis_limits import (
    AnalysisLimitConfigurationError,
    AnalysisLimitExceeded,
    reserve_chat_output,
)
from .channels import accept_inbound_message
from .chat_limits import reserve_workspace_reply
from .company_usage import admit_usage
from .models import (
    ChannelDirection,
    ChannelMessage,
    ChatReplyJob,
    ChatSession,
    ChatWidget,
    CommunicationChannel,
    Conversation,
    ConversationStatus,
    Customer,
    CustomerAccountLink,
)

SESSION_TTL = timedelta(hours=2)
PROOF_TTL = timedelta(minutes=5)
SESSION_DAILY_LIMIT = 250
SESSION_MESSAGE_LIMIT = 100
CHAT_TEXT_LIMIT = 2000
MAX_SESSION_REPLIES = 10
MAX_WIDGET_DAILY_REPLIES = 100
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


class ChatError(ValueError):
    def __init__(self, status, code, *, retry_after=None):
        self.status = status
        self.code = code
        self.retry_after = retry_after
        super().__init__(code)


def _digest(token):
    return sha256(token.encode("ascii")).hexdigest()


def _valid_token(token):
    return isinstance(token, str) and TOKEN_PATTERN.fullmatch(token)


def parse_public_uuid(value):
    if not isinstance(value, str) or len(value) != 36:
        raise ChatError(400, "invalid_request")
    try:
        return UUID(value)
    except ValueError:
        raise ChatError(400, "invalid_request") from None


@workspace_atomic
def create_chat_session(widget, origin):
    current = ChatWidget.objects.select_for_update().get(pk=widget.pk)
    if not current.enabled or origin not in current.allowed_origins:
        raise ChatError(404, "widget_unavailable")
    now = timezone.now()
    if current.creation_day != now.date():
        current.creation_day = now.date()
        current.sessions_created = 0
    if current.sessions_created >= SESSION_DAILY_LIMIT:
        raise ChatError(429, "session_limit")
    current.sessions_created += 1
    current.save(update_fields=["creation_day", "sessions_created"])
    token = token_urlsafe(32)
    session = ChatSession.objects.create(
        widget=current,
        origin=origin,
        token_digest=_digest(token),
        access_revision=current.access_revision,
        expires_at=now + SESSION_TTL,
    )
    return session, token


def _live_sessions():
    return ChatSession.objects.filter(
        revoked_at__isnull=True, expires_at__gt=timezone.now()
    )


def current_session(widget, origin, authorization, *, lock=False):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not _valid_token(token):
        raise ChatError(401, "invalid_session")
    query = _live_sessions()
    if lock:
        query = query.select_for_update(of=("self",))
    session = query.filter(
        widget=widget,
        widget__enabled=True,
        widget__allowed_origins__contains=[origin],
        origin=origin,
        token_digest=_digest(token),
        access_revision=F("widget__access_revision"),
    ).first()
    if session is None:
        raise ChatError(401, "invalid_session")
    return session


def _active_links():
    return CustomerAccountLink.objects.filter(
        is_active=True,
        user__is_active=True,
        user__is_staff=False,
        user__is_superuser=False,
    ).exclude(user__groups__name__in=SUPPORT_GROUPS)


def verified_chat_customer(session):
    if session.verified_link_id is None:
        return None
    return (
        _active_links()
        .filter(pk=session.verified_link_id)
        .values_list("customer_id", flat=True)
        .first()
    )


@workspace_atomic
def issue_chat_proof(session_id, link_id):
    session = (
        _live_sessions()
        .select_for_update(of=("self",))
        .filter(
            pk=session_id,
            widget__enabled=True,
            access_revision=F("widget__access_revision"),
        )
        .first()
    )
    link = _active_links().filter(pk=link_id).first()
    if session is None or link is None or session.verified_link_id is not None:
        raise ChatError(400, "proof_unavailable")
    token = token_urlsafe(32)
    session.proof_link = link
    session.proof_digest = _digest(token)
    session.proof_expires_at = timezone.now() + PROOF_TTL
    session.save(update_fields=["proof_link", "proof_digest", "proof_expires_at"])
    return token


def redeem_chat_proof(session, token):
    if (
        session.verified_link_id is not None
        or not _valid_token(token)
        or not session.proof_expires_at
        or session.proof_expires_at <= timezone.now()
        or not compare_digest(session.proof_digest, _digest(token))
        or not _active_links().filter(pk=session.proof_link_id).exists()
    ):
        raise ChatError(400, "invalid_proof")
    session.verified_link_id = session.proof_link_id
    session.proof_link = None
    session.proof_digest = ""
    session.proof_expires_at = None
    session.save(
        update_fields=[
            "verified_link",
            "proof_link",
            "proof_digest",
            "proof_expires_at",
        ]
    )


def public_chat_events(session, customer_id=None):
    visible = Q(audience_customer_id__isnull=True)
    if customer_id is not None:
        visible |= Q(audience_customer_id=customer_id)
    return ChannelMessage.objects.filter(
        visible,
        channel=CommunicationChannel.CHAT,
        channel_account=str(session.widget_id),
        message__conversation_id=session.conversation_id,
    ).select_related("message")


def accept_chat_message(session, event_id, text):
    text = validate_chat_text(text)
    # The channel's deduplication ledger is shared by all sessions of a widget.
    external_id = f"{session.pk}:{event_id}"
    existing = public_chat_events(session).filter(external_id=external_id).first()
    if existing is not None:
        if (
            existing.direction != ChannelDirection.INBOUND
            or existing.message.content != text
        ):
            raise ChatError(409, "message_conflict")
        return existing, False
    if session.messages_accepted >= SESSION_MESSAGE_LIMIT:
        raise ChatError(429, "message_limit")
    if session.conversation_id is None:
        customer_id = Customer.objects.create(
            name="Chat visitor",
            email=f"visitor-{session.pk}@chat.invalid",
        ).pk
    else:
        ticket = Conversation.objects.select_for_update().get(
            pk=session.conversation_id
        )
        if ticket.status not in {ConversationStatus.OPEN, ConversationStatus.PENDING}:
            raise ChatError(409, "chat_closed")
        customer_id = ticket.customer_id
    message, _ = accept_inbound_message(
        channel=CommunicationChannel.CHAT,
        account=str(session.widget_id),
        thread_id=str(session.pk),
        external_id=external_id,
        customer_id=customer_id,
        subject="Website chat",
        content=text,
    )
    session.conversation_id = message.conversation_id
    session.messages_accepted += 1
    session.save(update_fields=["conversation", "messages_accepted"])
    event = message.channel_event
    if session.widget.automated_replies and not (
        session.handoff_requested_at or session.human_started_at
    ):
        _enqueue_chat_reply(session, event)
    return event, True


def validate_chat_text(text):
    if not isinstance(text, str) or len(text) > CHAT_TEXT_LIMIT or not text.strip():
        raise ChatError(400, "invalid_message")
    if any(
        (ord(char) < 32 and char not in "\r\n\t") or 0xD800 <= ord(char) <= 0xDFFF
        for char in text
    ):
        raise ChatError(400, "invalid_message")
    return text.strip()


def reserve_reply_ai(event, now):
    try:
        reserve_chat_output(now)
    except (AnalysisLimitConfigurationError, AnalysisLimitExceeded):
        return False
    admit_usage(event.message_id, "chat_reply", now)
    return True


def _enqueue_chat_reply(session, event):
    if session.replies_enqueued >= MAX_SESSION_REPLIES:
        return
    widget = ChatWidget.objects.select_for_update().get(pk=session.widget_id)
    if (
        not widget.enabled
        or not widget.automated_replies
        or session.origin not in widget.allowed_origins
    ):
        return
    now = timezone.now()
    today = now.date()
    if widget.reply_day != today:
        widget.reply_day = today
        widget.replies_enqueued = 0
    if widget.replies_enqueued >= MAX_WIDGET_DAILY_REPLIES:
        return
    if not reserve_workspace_reply():
        return
    ChatReplyJob.objects.create(
        session=session, source=event, ai_budget_reserved=reserve_reply_ai(event, now)
    )
    session.replies_enqueued += 1
    session.save(update_fields=["replies_enqueued"])
    widget.replies_enqueued += 1
    widget.save(update_fields=["reply_day", "replies_enqueued"])
