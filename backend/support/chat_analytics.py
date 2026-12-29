from datetime import UTC, timedelta

from django.db.models import Avg, Count, Exists, F, OuterRef, Q, Subquery
from django.utils import timezone

from .dashboard import _duration
from .feedback import feedback_aggregates
from .models import (
    ChannelDirection,
    ChannelMessage,
    ChatReplyJob,
    ChatSession,
    CommunicationChannel,
    ConversationStatus,
    DeliveryStatus,
)

REPORT_DAYS = (7, 30, 90)
RESOLVED = (ConversationStatus.RESOLVED, ConversationStatus.CLOSED)
ANSWER_OUTCOMES = ("knowledge", "order")


def _rate(numerator, denominator):
    return {
        "numerator": numerator,
        "denominator": denominator,
        "percent": round(100 * numerator / denominator, 2) if denominator else None,
    }


def chat_analytics(*, days=30, now=None):
    end = (now or timezone.now()).astimezone(UTC)
    start = end - timedelta(days=days)
    cohort = ChatSession.objects.filter(
        conversation__channel=CommunicationChannel.CHAT,
        conversation__created_at__gte=start,
        conversation__created_at__lt=end,
    )
    channel_events = ChannelMessage.objects.filter(
        channel=CommunicationChannel.CHAT,
        message__created_at__lt=end,
    )
    events_for_chat = channel_events.filter(
        message__conversation_id=OuterRef("conversation_id")
    )
    inbound = events_for_chat.filter(direction=ChannelDirection.INBOUND)
    outbound = events_for_chat.filter(
        direction=ChannelDirection.OUTBOUND,
        delivery_status=DeliveryStatus.SENT,
    )
    answered = ChatReplyJob.objects.filter(
        session_id=OuterRef("pk"),
        status="completed",
        outcome__in=ANSWER_OUTCOMES,
        response__delivery_status=DeliveryStatus.SENT,
        response__message__created_at__lt=end,
    )
    substantive = outbound.filter(
        Q(external_id__startswith="staff:")
        | Exists(
            ChatReplyJob.objects.filter(
                response_id=OuterRef("pk"),
                status="completed",
                outcome__in=ANSWER_OUTCOMES,
            )
        )
    )
    cohort = cohort.annotate(
        first_message=Subquery(
            inbound.order_by("message__created_at").values("message__created_at")[:1]
        ),
        first_reply=Subquery(
            substantive.order_by("message__created_at").values("message__created_at")[
                :1
            ]
        ),
        bot_answered=Exists(answered),
        human_replied=Exists(outbound.filter(external_id__startswith="staff:")),
    )
    sampled = Q(first_message__isnull=False, first_reply__gte=F("first_message"))
    handoff = Q(handoff_requested_at__lt=end) | Q(human_started_at__lt=end)
    ended = Q(conversation__status__in=RESOLVED)
    counts = cohort.aggregate(
        chats=Count("pk"),
        resolved=Count("pk", filter=ended),
        handoff=Count("pk", filter=handoff),
        takeover=Count("pk", filter=Q(human_started_at__lt=end)),
        contained=Count(
            "pk", filter=ended & ~handoff & Q(bot_answered=True, human_replied=False)
        ),
        samples=Count("pk", filter=sampled),
        average=Avg(F("first_reply") - F("first_message"), filter=sampled),
    )
    usage = channel_events.filter(
        message__conversation_id__in=cohort.values("conversation_id"),
    ).aggregate(
        visitor=Count("pk", filter=Q(direction=ChannelDirection.INBOUND)),
        staff=Count(
            "pk",
            filter=Q(
                direction=ChannelDirection.OUTBOUND,
                delivery_status=DeliveryStatus.SENT,
                external_id__startswith="staff:",
            ),
        ),
    )
    jobs = ChatReplyJob.objects.filter(
        session_id__in=cohort.values("pk"),
        created_at__lt=end,
    ).aggregate(
        pending=Count("pk", filter=Q(status__in=("queued", "running"))),
        completed=Count("pk", filter=Q(status="completed")),
        fallback=Count("pk", filter=Q(status="completed", outcome="fallback")),
        skipped=Count("pk", filter=Q(status="skipped")),
    )
    feedback = feedback_aggregates(start, end)
    return {
        "period": {"start": start.isoformat(), "end": end.isoformat(), "days": days},
        "sessions": ChatSession.objects.filter(
            created_at__gte=start, created_at__lt=end
        ).count(),
        "chats": counts["chats"],
        "resolved": counts["resolved"],
        "visitor_messages": usage["visitor"],
        "staff_replies": usage["staff"],
        "takeovers": counts["takeover"],
        "handoff_rate": _rate(counts["handoff"], counts["chats"]),
        "containment_rate": _rate(counts["contained"], counts["resolved"]),
        "first_reply_time": _duration(counts["average"], counts["samples"]),
        "automatic": {
            "pending": jobs["pending"],
            "completed": jobs["completed"],
            "skipped": jobs["skipped"],
            "fallback_rate": _rate(jobs["fallback"], jobs["completed"]),
        },
        "feedback": {
            channel: {
                "response_rate": _rate(row["responded"], row["invited"]),
                "csat": _rate(row["positive"], row["responded"]),
            }
            for channel, row in feedback.items()
        },
    }
