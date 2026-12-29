from django.utils import timezone

from config.chat_surface import chat_surface_enabled

from .channels import queue_channel_reply
from .chat_sessions import ChatError, validate_chat_text
from .chat_settings import within_office_hours
from .models import (
    ChannelMessage,
    Conversation,
    ConversationStatus,
    DeliveryStatus,
    Message,
    MessageSender,
    TicketAction,
)
from .ticket_workflow import change_ticket

OPEN_STATUSES = {ConversationStatus.OPEN, ConversationStatus.PENDING}


def handoff_state(session, ticket):
    if (
        session.revoked_at
        or session.expires_at <= timezone.now()
        or (ticket is not None and ticket.status not in OPEN_STATUSES)
    ):
        return "closed"
    if session.human_started_at:
        return "human"
    if session.handoff_requested_at:
        return "waiting"
    return "bot"


def visitor_handoff(session, widget):
    state = handoff_state(session, session.conversation)
    return {
        "state": state,
        "available": (
            state == "bot"
            and session.conversation_id is not None
            and widget.handoff_enabled
            and within_office_hours(widget)
        ),
    }


def request_human(session, widget):
    if session.conversation_id is None:
        raise ChatError(409, "handoff_unavailable")
    ticket = Conversation.objects.select_for_update().get(pk=session.conversation_id)
    session.conversation = ticket
    state = handoff_state(session, ticket)
    if state in {"human", "waiting"}:
        return visitor_handoff(session, widget)
    if (
        state == "closed"
        or not widget.handoff_enabled
        or not within_office_hours(widget)
    ):
        raise ChatError(409, "handoff_unavailable")
    session.handoff_requested_at = timezone.now()
    session.save(update_fields=["handoff_requested_at"])
    Conversation.objects.filter(pk=ticket.pk).update(updated_at=timezone.now())
    return visitor_handoff(session, widget)


def staff_chat_access(session, ticket, actor):
    widget = session.widget
    return (
        chat_surface_enabled()
        and widget.enabled
        and session.access_revision == widget.access_revision
        and session.origin in widget.allowed_origins
        and ticket.status in OPEN_STATUSES
        and session.expires_at > timezone.now()
        and session.revoked_at is None
        and ticket.assigned_to_id in {None, actor.pk}
    )


def take_over_chat(session, ticket, actor):
    if not staff_chat_access(session, ticket, actor):
        raise ChatError(409, "takeover_unavailable")
    if ticket.assigned_to_id is None:
        ticket = change_ticket(
            ticket.pk,
            actor=actor,
            action=TicketAction.ASSIGN,
            expected_updated_at=ticket.updated_at,
            assignee=actor.get_username(),
        )
    if session.human_started_at is None:
        session.human_started_at = timezone.now()
        session.save(update_fields=["human_started_at"])
        Conversation.objects.filter(pk=ticket.pk).update(updated_at=timezone.now())
    return ticket


def staff_chat_events(session):
    return ChannelMessage.objects.filter(
        channel="chat",
        channel_account=str(session.widget_id),
        message__conversation_id=session.conversation_id,
    ).select_related("message")


def publish_staff_reply(session, ticket, actor, client_id, text):
    text = validate_chat_text(text)
    if not session.human_started_at or ticket.assigned_to_id != actor.pk:
        raise ChatError(409, "reply_unavailable")
    external_id = f"staff:{session.pk}:{client_id}"
    existing = staff_chat_events(session).filter(external_id=external_id).first()
    if existing is not None:
        if existing.message.content != text:
            raise ChatError(409, "message_conflict")
        return existing, False
    if not staff_chat_access(session, ticket, actor):
        raise ChatError(409, "reply_unavailable")
    message = Message.objects.create(
        conversation=ticket, sender=MessageSender.AGENT, content=text
    )
    event = queue_channel_reply(message.pk)
    event.external_id = external_id
    event.delivery_status = DeliveryStatus.SENT
    event.save(update_fields=["external_id", "delivery_status"])
    Conversation.objects.filter(pk=ticket.pk).update(updated_at=timezone.now())
    return event, True
