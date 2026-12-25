from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import connections
from django.urls import reverse

from support.channels import (
    ChannelConflict,
    accept_inbound_message,
    queue_channel_reply,
)
from support.models import ChannelMessage, Conversation, Customer, Message

from . import postgres_model_tests

pytestmark = postgres_model_tests


def event(customer):
    return {
        "channel": "email",
        "account": "support@example.test",
        "thread_id": "ticket-1",
        "external_id": "message-1",
        "customer_id": customer.pk,
        "subject": "Refund",
        "content": "Please check my refund.",
    }


def test_channel_identity_and_inbox_filter(customer, agent_client, conversation):
    details = event(customer)
    message, created = accept_inbound_message(**details)
    assert created and message.sender == "customer"
    assert accept_inbound_message(**details) == (message, False)
    with pytest.raises(ChannelConflict):
        accept_inbound_message(**{**details, "thread_id": "unrelated-thread"})
    assert Conversation.objects.count() == 2
    response = agent_client.get(
        reverse("support:conversation-list"), {"status": "open", "channel": "email"}
    )
    [item] = response.json()["results"]
    assert item["id"] == str(message.conversation_id) and item["channel"] == "email"
    assert "channel_account" not in item and "external_thread_id" not in item
    assert (
        agent_client.get(
            reverse("support:conversation-list") + "?channel=email&channel=chat"
        ).status_code
        == 400
    )
    with pytest.raises(ValueError):
        queue_channel_reply(message.pk)
    local = Message.objects.create(
        conversation=conversation, sender="agent", content="Local note"
    )
    with pytest.raises(ValueError):
        queue_channel_reply(local.pk)
    reply = Message.objects.create(
        conversation=message.conversation, sender="agent", content="We can check."
    )
    queued = queue_channel_reply(reply.pk)
    assert queued.direction == "outbound" and queued.delivery_status == "queued"
    assert queue_channel_reply(reply.pk) == queued
    assert ChannelMessage.objects.count() == 2


def test_thread_cannot_change_customer_and_identity_is_account_scoped(customer):
    details = event(customer)
    first, _ = accept_inbound_message(**details)
    other = Customer.objects.create(name="Another", email="other@example.test")
    with pytest.raises(ChannelConflict):
        accept_inbound_message(
            **{**details, "customer_id": other.pk, "external_id": "message-2"}
        )
    assert Message.objects.count() == 1
    second, created = accept_inbound_message(
        **{**details, "account": "other@example.test", "customer_id": other.pk}
    )
    assert created and second.conversation_id != first.conversation_id


@pytest.mark.django_db(transaction=True)
def test_concurrent_connector_replays_produce_one_message(customer):
    barrier = Barrier(2)
    fields = event(customer)

    def receive():
        try:
            barrier.wait(timeout=10)
            message, created = accept_inbound_message(**fields)
            return message.pk, created
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: receive(), range(2)))
    assert results[0][0] == results[1][0]
    assert sorted(created for _, created in results) == [False, True]
    assert (
        Message.objects.count()
        == Conversation.objects.count()
        == ChannelMessage.objects.count()
        == 1
    )
