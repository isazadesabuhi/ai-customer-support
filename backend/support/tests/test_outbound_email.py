import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import httpx
import pytest
from django.contrib.auth.hashers import make_password
from django.db import connections
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from support.models import ChannelMessage, DraftResponse, EmailDelivery, EmailMailbox
from support.outbound_email import MAX_ATTEMPTS, SEND_LEASE, process_next_email

from . import postgres_model_tests
from .test_draft_api import draft_url, read_version, session
from .test_draft_api import manager as manager
from .test_inbound_email import MAILBOX, TEST_PASSWORD, URL, _basic, _payload

pytestmark = postgres_model_tests
CALLBACK = reverse("support:postmark-delivery")


@pytest.fixture
def email_draft(monkeypatch):
    EmailMailbox.objects.create(
        recipient=MAILBOX,
        credential_hash=make_password(TEST_PASSWORD),
        outbound_sender="team@example.test",
    )
    assert (
        APIClient()
        .post(URL, _payload(), format="json", HTTP_AUTHORIZATION=_basic())
        .status_code
        == 200
    )
    monkeypatch.setenv("POSTMARK_SERVER_TOKEN", "mock-only")
    return DraftResponse.objects.create(
        message=ChannelMessage.objects.get().message, content="Your approved draft."
    )


def _approve(draft, manager):
    client, headers = session(manager)
    assert (
        client.post(
            draft_url(draft, action="review"),
            {
                "decision": "approved",
                "expected_updated_at": read_version(client, draft),
            },
            format="json",
            **headers,
        ).status_code
        == 200
    )


def test_email_send_is_explicit_csrf_protected_and_idempotent(
    email_draft, manager, agent_user
):
    client, headers = session(agent_user)
    uri = draft_url(email_draft, action="send")
    assert client.get(uri).json() == {"status": None, "available": False}
    assert client.post(uri, {}, format="json", **headers).status_code == 409
    _approve(email_draft, manager)
    assert not EmailDelivery.objects.exists()
    assert client.get(uri).json() == {"status": None, "available": True}
    assert APIClient().post(uri).status_code == 403
    assert client.post(uri).status_code == 403
    assert (
        client.post(
            uri, {"to": "other@example.test"}, format="json", **headers
        ).status_code
        == 400
    )
    assert client.post(uri, {}, format="json", **headers).status_code == 202
    replay = client.post(uri, {}, format="json", **headers)
    assert replay.status_code == 200
    assert replay.json() == {"status": "queued", "available": False}
    assert EmailDelivery.objects.get().requested_by == agent_user
    assert ChannelMessage.objects.filter(direction="outbound").count() == 1


def test_worker_payload_and_authenticated_delivery_callbacks(
    email_draft, manager, agent_user
):
    _approve(email_draft, manager)
    client, headers = session(agent_user)
    uri = draft_url(email_draft, action="send")
    assert client.post(uri, {}, format="json", **headers).status_code == 202
    delivery = EmailDelivery.objects.get()
    provider_id = uuid4()

    def send(request):
        assert request.url == "https://api.postmarkapp.com/email"
        assert request.headers["X-Postmark-Server-Token"] == "mock-only"
        payload = json.loads(request.content)
        assert payload["To"] == "customer@example.test"
        assert payload["From"] == "team@example.test"
        assert payload["ReplyTo"] == MAILBOX
        assert payload["TextBody"] == "Your approved draft."
        assert payload["Metadata"] == {"support_delivery": str(delivery.pk)}
        assert {"Name": "In-Reply-To", "Value": "<original@example.test>"} in payload[
            "Headers"
        ]
        return httpx.Response(200, json={"ErrorCode": 0, "MessageID": str(provider_id)})

    with httpx.Client(transport=httpx.MockTransport(send)) as transport:
        assert process_next_email(client=transport)
        assert not process_next_email(client=transport)
    assert client.get(uri).json()["status"] == "sent"
    event = {
        "RecordType": "Delivery",
        "MessageID": str(provider_id),
        "Recipient": delivery.recipient,
    }
    webhook = APIClient(enforce_csrf_checks=True)
    assert webhook.post(CALLBACK, event, format="json").status_code == 401
    assert (
        webhook.post(
            CALLBACK,
            {**event, "Recipient": "other@example.test"},
            format="json",
            HTTP_AUTHORIZATION=_basic(),
        ).status_code
        == 403
    )
    for update in (
        event,
        event,
        {**event, "RecordType": "Bounce", "Email": delivery.recipient},
        event,
    ):
        assert (
            webhook.post(
                CALLBACK, update, format="json", HTTP_AUTHORIZATION=_basic()
            ).status_code
            == 200
        )
    assert client.get(uri).json()["status"] == "bounced"
    delivery.refresh_from_db()
    assert delivery.provider_id == provider_id
    assert delivery.attempts == 1


@pytest.mark.parametrize("interrupted", [False, True])
def test_uncertain_reply_reconciles_without_resending(
    email_draft, manager, agent_user, interrupted
):
    _approve(email_draft, manager)
    client, headers = session(agent_user)
    uri = draft_url(email_draft, action="send")
    assert client.post(uri, {}, format="json", **headers).status_code == 202
    delivery = EmailDelivery.objects.get()
    if interrupted:
        EmailDelivery.objects.update(started_at=timezone.now() - SEND_LEASE, attempts=1)
        ChannelMessage.objects.filter(pk=delivery.event_id).update(
            delivery_status="sending"
        )

    calls = []

    def timeout(request):
        calls.append(request)
        raise httpx.ReadTimeout("mocked timeout")

    with httpx.Client(transport=httpx.MockTransport(timeout)) as transport:
        assert process_next_email(client=transport)
        assert not process_next_email(client=transport)
    assert len(calls) == (0 if interrupted else 1)
    assert client.get(uri).json()["status"] == "uncertain"
    event = {
        "RecordType": "Delivery",
        "MessageID": str(uuid4()),
        "Recipient": delivery.recipient,
        "Metadata": {"support_delivery": str(delivery.pk)},
    }
    assert (
        APIClient()
        .post(CALLBACK, event, format="json", HTTP_AUTHORIZATION=_basic())
        .status_code
        == 200
    )
    assert client.get(uri).json()["status"] == "delivered"


def test_rate_limit_retries_are_bounded(email_draft, manager, agent_user):
    _approve(email_draft, manager)
    client, headers = session(agent_user)
    uri = draft_url(email_draft, action="send")
    assert client.post(uri, {}, format="json", **headers).status_code == 202

    with httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(429))
    ) as transport:
        for _ in range(MAX_ATTEMPTS):
            EmailDelivery.objects.update(next_attempt_at=timezone.now())
            assert process_next_email(client=transport)
            assert not process_next_email(client=transport)
    assert EmailDelivery.objects.get().attempts == MAX_ATTEMPTS
    assert client.get(uri).json()["status"] == "failed"


@pytest.mark.django_db(transaction=True)
def test_concurrent_send_requests_share_one_delivery(email_draft, manager, agent_user):
    _approve(email_draft, manager)
    uri = draft_url(email_draft, action="send")
    barrier = Barrier(2, timeout=10)

    def queue():
        try:
            client, headers = session(agent_user)
            barrier.wait()
            return client.post(uri, {}, format="json", **headers).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(queue) for _ in range(2)]
        assert sorted(request.result(timeout=15) for request in requests) == [200, 202]
    assert EmailDelivery.objects.count() == 1
