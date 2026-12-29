from datetime import UTC, datetime, timedelta
from uuid import uuid4

from django.urls import reverse

from support import chat_analytics as analytics
from support.models import (
    ChannelMessage,
    ChatReplyJob,
    ChatSession,
    ChatWidget,
    Conversation,
    Message,
)

from . import postgres_model_tests
from .test_draft_api import manager as manager
from .test_draft_api import session

pytestmark = postgres_model_tests
NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
START = NOW - timedelta(days=7)
URL = reverse("support:chat-analytics")


def _session(widget, created, customer=None, *, status="open", human=False):
    chat_id = uuid4()
    conversation = None
    if customer:
        conversation = Conversation.objects.create(
            customer=customer,
            subject="Private transcript title",
            status=status,
            channel="chat",
            channel_account=str(widget.pk),
            external_thread_id=str(chat_id),
        )
        Conversation.objects.filter(pk=conversation.pk).update(created_at=created)
    chat = ChatSession.objects.create(
        pk=chat_id,
        widget=widget,
        conversation=conversation,
        origin="https://shop.example.test",
        token_digest=uuid4().hex,
        expires_at=created + timedelta(hours=2),
        handoff_requested_at=created if human else None,
        human_started_at=created if human else None,
    )
    ChatSession.objects.filter(pk=chat.pk).update(created_at=created)
    return chat


def _event(chat, created, *, outbound=False, human=False):
    message = Message.objects.create(
        conversation_id=chat.conversation_id,
        sender="agent" if outbound else "customer",
        content="Do not expose this transcript content.",
    )
    Message.objects.filter(pk=message.pk).update(created_at=created)
    return ChannelMessage.objects.create(
        message=message,
        channel="chat",
        channel_account=str(chat.widget_id),
        direction="outbound" if outbound else "inbound",
        delivery_status="sent" if outbound else "received",
        external_id=f"staff:{uuid4()}" if human else str(uuid4()),
    )


def _bot_reply(chat, inbound, created, seconds, outcome):
    event = _event(chat, created + timedelta(seconds=seconds), outbound=True)
    job = ChatReplyJob.objects.create(
        session=chat,
        source=inbound,
        response=event,
        status="completed",
        outcome=outcome,
    )
    ChatReplyJob.objects.filter(pk=job.pk).update(created_at=created)


def test_analytics_from_recorded_events_and_documented_denominators(
    customer, manager, monkeypatch
):
    monkeypatch.setattr(analytics.timezone, "now", lambda: NOW)
    widget = ChatWidget.objects.create()
    direct = _session(widget, START, customer, status="resolved")
    source = _event(direct, START)
    _bot_reply(direct, source, START, 10, "knowledge")
    assisted = _session(widget, START, customer, status="closed", human=True)
    source = _event(assisted, START)
    _bot_reply(assisted, source, START, 4, "fallback")
    _event(assisted, START + timedelta(seconds=40), outbound=True, human=True)
    reopened = _session(widget, START, customer, status="open")
    source = _event(reopened, START)
    _bot_reply(reopened, source, START, 30, "order")
    unanswered = _session(widget, START, customer)
    for status in ("queued", "skipped"):
        source = _event(unanswered, START)
        job = ChatReplyJob.objects.create(
            session=unanswered, source=source, status=status
        )
        ChatReplyJob.objects.filter(pk=job.pk).update(created_at=START)
    _session(widget, START)
    _session(widget, NOW, customer)
    _session(widget, START - timedelta(seconds=1), customer)

    client, _ = session(manager)
    response = client.get(URL, {"days": 7})
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    assert b"Do not expose" not in response.content
    assert str(direct.pk).encode() not in response.content
    report = response.json()
    assert report == {
        "period": {"start": START.isoformat(), "end": NOW.isoformat(), "days": 7},
        "sessions": 5,
        "chats": 4,
        "resolved": 2,
        "visitor_messages": 5,
        "staff_replies": 1,
        "takeovers": 1,
        "handoff_rate": {"numerator": 1, "denominator": 4, "percent": 25},
        "containment_rate": {"numerator": 1, "denominator": 2, "percent": 50},
        "first_reply_time": {"average_seconds": 26.667, "samples": 3},
        "automatic": {
            "pending": 1,
            "completed": 3,
            "skipped": 1,
            "fallback_rate": {"numerator": 1, "denominator": 3, "percent": 33.33},
        },
        "feedback": {
            channel: {
                value: {"numerator": 0, "denominator": 0, "percent": None}
                for value in ("response_rate", "csat")
            }
            for channel in ("chat", "email")
        },
    }


def test_analytics_empty_period_and_manager_permissions(manager, agent_user):
    agent, _ = session(agent_user)
    assert agent.get(URL).status_code == 403
    client, _ = session(manager)
    for query in ("?days=5", "?days=7&days=30", "?days=bad"):
        assert client.get(URL + query).status_code == 400
    empty = client.get(URL).json()
    assert empty["first_reply_time"] == {"average_seconds": None, "samples": 0}
    for rate in ("handoff_rate", "containment_rate"):
        assert empty[rate] == {"numerator": 0, "denominator": 0, "percent": None}
