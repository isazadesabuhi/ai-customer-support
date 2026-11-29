from datetime import timedelta
from uuid import UUID

import pytest
from django.utils import timezone

from ai.conversation_context import ConversationTurn
from support.conversation_context import load_conversation_history
from support.models import Conversation, Message, MessageSender

from . import postgres_model_tests

pytestmark = postgres_model_tests


def create_message_at(conversation, *, sender, content, created_at, identifier=None):
    fields = {"id": UUID(int=identifier)} if identifier is not None else {}
    message = Message.objects.create(
        conversation=conversation, sender=sender, content=content, **fields
    )
    Message.objects.filter(pk=message.pk).update(created_at=created_at)
    message.created_at = created_at
    return message


def test_empty_history_for_first_message(message, django_assert_num_queries):
    with django_assert_num_queries(1):
        assert load_conversation_history(message) == ()


def test_history_uses_strict_order_and_only_the_target_conversation(
    conversation, customer
):
    now = timezone.now()
    target = create_message_at(
        conversation,
        sender=MessageSender.CUSTOMER,
        content="Target only",
        created_at=now,
        identifier=20,
    )
    other = Conversation.objects.create(customer=customer, subject="Unrelated")
    rows = (
        (conversation, MessageSender.AGENT, "Same time, later ID", now, 21),
        (conversation, MessageSender.AGENT, "  Même instant\n", now, 19),
        (conversation, MessageSender.SYSTEM, "Internal system message", now, 18),
        (
            conversation,
            MessageSender.CUSTOMER,
            "Earlier question",
            now - timedelta(seconds=1),
            25,
        ),
        (
            other,
            MessageSender.AGENT,
            "Another conversation",
            now - timedelta(seconds=1),
            22,
        ),
        (
            conversation,
            MessageSender.CUSTOMER,
            "Later timestamp",
            now + timedelta(seconds=1),
            17,
        ),
    )
    for parent, sender, text, timestamp, pk in rows:
        create_message_at(
            parent, sender=sender, content=text, created_at=timestamp, identifier=pk
        )
    assert load_conversation_history(target) == (
        ConversationTurn("customer", "Earlier question"),
        ConversationTurn("agent", "  Même instant\n"),
    )


def test_selects_six_latest_eligible_turns_in_one_bounded_query(
    message, django_assert_num_queries
):
    for index in range(1, 9):
        create_message_at(
            message.conversation,
            sender=MessageSender.AGENT,
            content=f"Eligible turn {index}",
            created_at=message.created_at - timedelta(seconds=index),
        )
    create_message_at(
        message.conversation,
        sender=MessageSender.SYSTEM,
        content="Filtered before limit",
        created_at=message.created_at - timedelta(milliseconds=500),
    )
    with django_assert_num_queries(1) as queries:
        history = load_conversation_history(message)

    assert history == tuple(
        ConversationTurn("agent", f"Eligible turn {i}") for i in range(6, 0, -1)
    )
    sql = queries.captured_queries[0]["sql"]
    assert "LIMIT 6" in sql.upper()
    selected = sql.partition(" FROM ")[0].removeprefix("SELECT ")
    assert {column.partition(" AS ")[0] for column in selected.split(", ")} == {
        '"support_message"."sender"',
        '"support_message"."content"',
    }


@pytest.mark.parametrize(
    "recent_first, kept",
    [
        (["é" * 4_000, "skip"], 1),
        (["a" * 2_000, "界" * 2_000, "skip"], 2),
        (["a" * 3_000, "b" * 1_001, "Would fit if skipping a turn"], 1),
        (["界" * 4_001, "Would fit if skipping a turn"], 0),
    ],
)
def test_character_budget_stops_at_first_turn_that_does_not_fit(
    message, recent_first, kept
):
    for index, content in enumerate(recent_first):
        create_message_at(
            message.conversation,
            sender=MessageSender.CUSTOMER,
            content=content,
            created_at=message.created_at - timedelta(seconds=index + 1),
        )

    assert load_conversation_history(message) == tuple(
        ConversationTurn("customer", content)
        for content in reversed(recent_first[:kept])
    )
