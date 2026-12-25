import base64
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.db import connections
from django.urls import reverse
from rest_framework.test import APIClient

from support.email_webhooks import MAX_EMAIL_PAYLOAD
from support.models import ChannelMessage, Conversation, Customer, EmailMailbox, Message

from . import postgres_model_tests

pytestmark = postgres_model_tests
URL = reverse("support:postmark-inbound")
MAILBOX = "support@example.test"
TEST_PASSWORD = "synthetic-webhook-password-for-tests"


def _basic(mailbox=MAILBOX, password=TEST_PASSWORD):
    return "Basic " + base64.b64encode(f"{mailbox}:{password}".encode()).decode()


def _payload(**fields):
    return {
        "MessageID": str(uuid4()),
        "OriginalRecipient": MAILBOX,
        "From": "Customer@example.test",
        "FromName": "Example Customer",
        "Subject": "Order question",
        "TextBody": "Where is my order?",
        "Headers": [{"Name": "Message-ID", "Value": "<original@example.test>"}],
        **fields,
    }


@pytest.fixture
def mailbox():
    return EmailMailbox.objects.create(
        recipient=MAILBOX, credential_hash=make_password(TEST_PASSWORD)
    )


def test_authenticated_receipt_replay_and_unified_inbox(mailbox, agent_client):
    client = APIClient(enforce_csrf_checks=True)
    event = _payload(
        StrippedTextReply="One more question",
        HtmlBody="<b>Ignore HTML</b>",
        Attachments=[{"Content": "ignored"}],
    )
    assert client.post(URL, event, format="json").status_code == 401
    assert (
        client.post(
            URL, event, format="json", HTTP_AUTHORIZATION=_basic(password="bad")
        ).status_code
        == 401
    )
    assert not Customer.objects.exists()
    assert client.post(
        URL, event, format="json", HTTP_AUTHORIZATION=_basic()
    ).json() == {"status": "accepted"}
    assert client.post(
        URL, event, format="json", HTTP_AUTHORIZATION=_basic()
    ).json() == {"status": "duplicate"}
    assert (
        client.post(
            URL,
            {**event, "StrippedTextReply": "Changed!"},
            format="json",
            HTTP_AUTHORIZATION=_basic(),
        ).status_code
        == 409
    )
    assert Customer.objects.get().email == "customer@example.test"
    record = ChannelMessage.objects.get()
    assert record.internet_message_id == "<original@example.test>"
    [ticket] = agent_client.get(
        reverse("support:conversation-list"), {"channel": "email"}
    ).json()["results"]
    assert ticket["status"] == "open" and ticket["channel"] == "email"
    [message] = agent_client.get(
        reverse("support:conversation-messages", args=[ticket["id"]])
    ).json()["results"]
    assert message["content"] == "One more question"
    assert "sender_address" not in message and "internet_message_id" not in message


def test_references_require_matching_mailbox_and_sender(mailbox):
    client = APIClient()
    assert (
        client.post(
            URL, _payload(), format="json", HTTP_AUTHORIZATION=_basic()
        ).status_code
        == 200
    )
    headers = [{"Name": "In-Reply-To", "Value": "<original@example.test>"}]
    reply = _payload(Headers=headers)
    assert (
        client.post(URL, reply, format="json", HTTP_AUTHORIZATION=_basic()).status_code
        == 200
    )
    assert Conversation.objects.count() == 1
    assert Message.objects.count() == 2
    other = _payload(From="other@example.test", Headers=headers)
    assert (
        client.post(URL, other, format="json", HTTP_AUTHORIZATION=_basic()).status_code
        == 200
    )
    assert Conversation.objects.count() == 2
    assert (
        client.post(
            URL,
            _payload(OriginalRecipient="wrong@example.test"),
            format="json",
            HTTP_AUTHORIZATION=_basic(),
        ).status_code
        == 403
    )


def test_loops_and_invalid_or_large_payloads_are_safe(mailbox):
    client = APIClient()
    headers = {"HTTP_AUTHORIZATION": _basic()}
    for event in (
        _payload(From=MAILBOX, TextBody=""),
        _payload(Headers=[{"Name": "Auto-Submitted", "Value": "auto-replied"}]),
    ):
        assert client.post(URL, event, format="json", **headers).json() == {
            "status": "ignored"
        }
    assert (
        client.post(
            URL,
            _payload(TextBody="", HtmlBody="<p>Only HTML</p>"),
            format="json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        client.post(
            URL,
            b"x" * (MAX_EMAIL_PAYLOAD + 1),
            content_type="application/json",
            **headers,
        ).status_code
        == 413
    )
    assert (
        client.post(URL, b"{", content_type="application/json", **headers).status_code
        == 400
    )
    assert not Message.objects.exists()
    assert (
        client.post(
            URL, _payload(TextBody="x" * 15000), format="json", **headers
        ).status_code
        == 200
    )
    assert Message.objects.get().content.endswith("[Message truncated]")


@pytest.mark.django_db(transaction=True)
def test_concurrent_replays_create_one_email_message(mailbox):
    event = _payload()
    barrier = Barrier(2)

    def receive():
        try:
            barrier.wait(timeout=10)
            return (
                APIClient()
                .post(URL, event, format="json", HTTP_AUTHORIZATION=_basic())
                .json()["status"]
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: receive(), range(2))) == [
            "accepted",
            "duplicate",
        ]
    assert (
        Customer.objects.count()
        == Message.objects.count()
        == ChannelMessage.objects.count()
        == 1
    )


def test_mailbox_rotation_disables_old_secret(mailbox, monkeypatch):
    new_secret = "different-synthetic-webhook-password"
    monkeypatch.setenv("POSTMARK_WEBHOOK_SECRET", new_secret)
    call_command("configure_postmark_mailbox", recipient=MAILBOX)
    client = APIClient()
    assert (
        client.post(
            URL, _payload(), format="json", HTTP_AUTHORIZATION=_basic()
        ).status_code
        == 401
    )
    assert (
        client.post(
            URL,
            _payload(),
            format="json",
            HTTP_AUTHORIZATION=_basic(password=new_secret),
        ).status_code
        == 200
    )
    call_command("configure_postmark_mailbox", recipient=MAILBOX, disable=True)
    assert (
        client.post(
            URL,
            _payload(),
            format="json",
            HTTP_AUTHORIZATION=_basic(password=new_secret),
        ).status_code
        == 401
    )
