from datetime import timedelta
from hashlib import sha256
from secrets import token_urlsafe

from django.db.models import Count, Q
from django.utils import timezone

from config.workspace import workspace_atomic

from .chat_sessions import TOKEN_PATTERN, ChatError
from .models import (
    CommunicationChannel,
    Conversation,
    ConversationStatus,
    CustomerFeedback,
    FeedbackInvitation,
    TicketAction,
    TicketEvent,
)

FEEDBACK_TTL = timedelta(days=3)
FEEDBACK_CHANNELS = (CommunicationChannel.CHAT, CommunicationChannel.EMAIL)


def _resolution(conversation):
    if conversation.channel not in FEEDBACK_CHANNELS or conversation.status not in {
        ConversationStatus.RESOLVED,
        ConversationStatus.CLOSED,
    }:
        return None
    latest = TicketEvent.objects.filter(
        conversation=conversation,
        action__in=(TicketAction.RESOLVE, TicketAction.REOPEN),
    ).first()
    return latest if latest and latest.action == TicketAction.RESOLVE else None


def feedback_state(conversation):
    if conversation is None:
        return {"available": False, "submitted": False}
    submitted = CustomerFeedback.objects.filter(
        invitation__conversation=conversation
    ).exists()
    return {
        "available": not submitted and _resolution(conversation) is not None,
        "submitted": submitted,
    }


def _digest(proof):
    if not isinstance(proof, str) or not TOKEN_PATTERN.fullmatch(proof):
        raise ChatError(404, "feedback_unavailable")
    return sha256(proof.encode("ascii")).hexdigest()


@workspace_atomic
def issue_feedback(conversation_id, channel):
    ticket = (
        Conversation.objects.select_for_update()
        .filter(pk=conversation_id, channel=channel)
        .first()
    )
    resolution = _resolution(ticket) if ticket else None
    if resolution is None:
        raise ChatError(409, "feedback_unavailable")
    if CustomerFeedback.objects.filter(invitation__conversation=ticket).exists():
        raise ChatError(409, "feedback_already_submitted")
    proof = token_urlsafe(32)
    expiry = timezone.now() + FEEDBACK_TTL
    FeedbackInvitation.objects.update_or_create(
        conversation=ticket,
        defaults={
            "resolution": resolution,
            "proof_digest": _digest(proof),
            "expires_at": expiry,
        },
    )
    return {"proof": proof, "expires_at": expiry.isoformat()}


def _feedback_content(rating, comment):
    if type(rating) is not int or not 1 <= rating <= 5:
        raise ChatError(400, "invalid_rating")
    if (
        not isinstance(comment, str)
        or len(comment) > 1000
        or any(
            (ord(char) < 32 and char not in "\r\n\t") or 0xD800 <= ord(char) <= 0xDFFF
            for char in comment
        )
    ):
        raise ChatError(400, "invalid_comment")
    return comment.strip()


@workspace_atomic
def submit_feedback(proof, rating, comment, *, channel, conversation_id=None):
    digest = _digest(proof)
    matches = FeedbackInvitation.objects.filter(
        proof_digest=digest,
        conversation__channel=channel,
        expires_at__gt=timezone.now(),
    )
    if channel == CommunicationChannel.CHAT:
        matches = matches.filter(conversation_id=conversation_id)
    ticket_id = matches.values_list("conversation_id", flat=True).first()
    if ticket_id is None:
        raise ChatError(404, "feedback_unavailable")
    ticket = Conversation.objects.select_for_update().filter(pk=ticket_id).first()
    if ticket is None:
        raise ChatError(404, "feedback_unavailable")
    invitation = matches.filter(conversation=ticket).first()
    resolution = _resolution(ticket)
    if (
        invitation is None
        or resolution is None
        or invitation.resolution_id != resolution.pk
    ):
        raise ChatError(404, "feedback_unavailable")
    text = _feedback_content(rating, comment)
    existing = CustomerFeedback.objects.filter(invitation=invitation).first()
    if existing is not None:
        if existing.rating != rating or existing.comment != text:
            raise ChatError(409, "feedback_already_submitted")
        return False
    CustomerFeedback.objects.create(invitation=invitation, rating=rating, comment=text)
    return True


def feedback_aggregates(start, end):
    rows = (
        FeedbackInvitation.objects.filter(
            invited_at__gte=start,
            invited_at__lt=end,
        )
        .values("conversation__channel")
        .annotate(
            invited=Count("pk"),
            responded=Count("pk", filter=Q(response__submitted_at__lt=end)),
            positive=Count(
                "pk", filter=Q(response__submitted_at__lt=end, response__rating__gte=4)
            ),
        )
    )
    by_channel = {row["conversation__channel"]: row for row in rows}
    return {
        channel: {
            "invited": by_channel.get(channel, {}).get("invited", 0),
            "responded": by_channel.get(channel, {}).get("responded", 0),
            "positive": by_channel.get(channel, {}).get("positive", 0),
        }
        for channel in FEEDBACK_CHANNELS
    }
