import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connections
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from support.models import (
    ChannelMessage,
    ChatSession,
    ChatWidget,
    CustomerAccountLink,
    Message,
)

from . import postgres_model_tests

pytestmark = postgres_model_tests
ORIGIN = "https://shop.example.test"
OTHER_ORIGIN = "https://other.example.test"


def _url(widget, action):
    return reverse(f"support:chat-{action}", args=[widget.pk])


def origin_client(origin=ORIGIN, **settings):
    return APIClient(enforce_csrf_checks=True, HTTP_ORIGIN=origin, **settings)


def create_visitor(client, widget):
    response = client.post(_url(widget, "sessions"), {}, format="json")
    assert response.status_code == 201
    result = response.json()
    return result, {"HTTP_AUTHORIZATION": f"Bearer {result['token']}"}


@pytest.fixture
def widget(settings):
    settings.CHAT_PILOT_ENABLED = True
    return ChatWidget.objects.create(
        enabled=True, allowed_origins=[ORIGIN, OTHER_ORIGIN]
    )


def test_pilot_widget_and_origin_are_required(widget, settings):
    uri = _url(widget, "sessions")
    for origin in ("", "null", "https://unapproved.example.test"):
        response = origin_client(origin).post(uri, {}, format="json")
        assert response.status_code == 404
        assert "Access-Control-Allow-Origin" not in response
    disabled = ChatWidget.objects.create(allowed_origins=[ORIGIN])
    assert (
        origin_client().post(_url(disabled, "sessions"), {}, format="json").status_code
        == 404
    )
    settings.CHAT_PILOT_ENABLED = False
    assert origin_client().post(uri, {}, format="json").status_code == 404
    assert not ChatSession.objects.exists()


def test_cors_is_widget_specific_and_staff_cookie_does_not_authorize_visitor(
    widget, agent_user
):
    client = origin_client()
    uri = _url(widget, "messages")
    preflight = client.options(
        uri,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization, content-type",
    )
    assert preflight.status_code == 204
    assert preflight["Access-Control-Allow-Origin"] == ORIGIN
    assert "Access-Control-Allow-Credentials" not in preflight
    assert "Origin" in preflight["Vary"]
    assert (
        client.options(
            uri,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="x-csrftoken",
        ).status_code
        == 403
    )
    client.force_login(agent_user)
    assert client.get(uri).status_code == 401
    visitor, auth = create_visitor(client, widget)
    assert visitor["verified"] is False
    assert visitor["token"] != ChatSession.objects.get().token_digest
    assert "no-store" in client.get(uri, **auth)["Cache-Control"]
    assert origin_client(OTHER_ORIGIN).get(uri, **auth).status_code == 401
    other = ChatWidget.objects.create(enabled=True, allowed_origins=[ORIGIN])
    assert client.get(_url(other, "messages"), **auth).status_code == 401
    assert (
        origin_client().get(reverse("support:conversation-list"), **auth).status_code
        == 403
    )


def test_message_retries_and_history_exclude_staff_notes_and_another_visitor(widget):
    client = origin_client()
    _, auth = create_visitor(client, widget)
    _, other = create_visitor(client, widget)
    body = {"client_id": str(uuid4()), "text": "Where is my receipt?"}
    uri = _url(widget, "messages")
    response = client.post(uri, body, format="json", **auth)
    assert response.status_code == 201
    duplicate = client.post(uri, body, format="json", **auth)
    assert duplicate.status_code == 200 and duplicate.json() == response.json()
    assert (
        client.post(
            uri, {**body, "text": "Different"}, format="json", **auth
        ).status_code
        == 409
    )
    event = ChannelMessage.objects.get()
    Message.objects.create(
        conversation=event.message.conversation, sender="agent", content="Internal"
    )
    history = client.get(uri, **auth).json()
    assert history["results"] == [response.json()]
    assert client.get(uri, {"after": history["cursor"]}, **auth).json()["results"] == []
    assert client.get(uri, **other).json()["results"] == []
    assert client.post(uri, body, format="json", **other).status_code == 201
    assert client.get(uri, {"after": "9" * 20}, **auth).status_code == 400


def test_same_origin_browser_reads_when_fetch_omits_origin(settings):
    settings.CHAT_PILOT_ENABLED = True
    own_origin = "http://testserver"
    widget = ChatWidget.objects.create(enabled=True, allowed_origins=[own_origin])
    _, auth = create_visitor(origin_client(own_origin), widget)
    uri = _url(widget, "messages")
    client = APIClient()
    assert client.get(uri, **auth).status_code == 404
    assert client.get(uri, HTTP_SEC_FETCH_SITE="same-origin", **auth).status_code == 200


def test_bounds_and_revocation(widget, monkeypatch):
    monkeypatch.setattr("support.chat_sessions.SESSION_DAILY_LIMIT", 2)
    monkeypatch.setattr("support.chat_sessions.SESSION_MESSAGE_LIMIT", 1)
    client = origin_client()
    _, auth = create_visitor(client, widget)
    expired, expired_auth = create_visitor(client, widget)
    assert client.post(_url(widget, "sessions"), {}, format="json").status_code == 429
    session_uri = _url(widget, "session")
    ChatSession.objects.filter(pk=expired["id"]).update(expires_at=timezone.now())
    assert client.get(session_uri, **expired_auth).status_code == 401
    uri = _url(widget, "messages")
    base = {"client_id": str(uuid4())}
    for invalid in ("\x00", "\ud800", "x" * 2001):
        assert (
            client.post(
                uri,
                json.dumps({**base, "text": invalid}),
                content_type="application/json",
                **auth,
            ).status_code
            == 400
        )
    assert (
        client.post(
            uri,
            '{"text":"' + "x" * 17000 + '"}',
            content_type="application/json",
            **auth,
        ).status_code
        == 413
    )
    assert (
        client.post(uri, {**base, "text": "First"}, format="json", **auth).status_code
        == 201
    )
    assert (
        client.post(
            uri, {"client_id": str(uuid4()), "text": "Second"}, format="json", **auth
        ).status_code
        == 429
    )
    assert client.delete(session_uri, **auth).status_code == 204
    assert client.get(session_uri, **auth).status_code == 401


def test_only_bound_live_proof_verifies_and_link_revocation_is_immediate(
    widget, customer, reviewer
):
    link = CustomerAccountLink.objects.create(
        customer=customer, user=reviewer, is_active=True
    )
    client = origin_client()
    visitor, auth = create_visitor(client, widget)
    _, other = create_visitor(client, widget)
    output = StringIO()
    call_command(
        "issue_chat_proof",
        "--session",
        visitor["id"],
        "--verified-link",
        str(link.pk),
        stdout=output,
    )
    proof = output.getvalue().strip()
    with_expiry = ChatSession.objects.get(pk=visitor["id"])
    assert proof != with_expiry.proof_digest
    uri = _url(widget, "verify")
    assert (
        client.post(
            uri, {"customer_id": str(customer.pk)}, format="json", **auth
        ).status_code
        == 400
    )
    assert client.post(uri, {"proof": proof}, format="json", **other).status_code == 400
    ChatSession.objects.filter(pk=visitor["id"]).update(
        proof_expires_at=timezone.now() - timedelta(seconds=1)
    )
    assert client.post(uri, {"proof": proof}, format="json", **auth).status_code == 400
    ChatSession.objects.filter(pk=visitor["id"]).update(
        proof_expires_at=with_expiry.proof_expires_at
    )
    verified = client.post(uri, {"proof": proof}, format="json", **auth).json()
    assert verified["verified"] is True
    assert set(verified) == {"verified", "id", "expires_at", "language"}
    assert client.post(uri, {"proof": proof}, format="json", **auth).status_code == 400
    link.is_active = False
    link.save(update_fields=["is_active"])
    assert client.get(_url(widget, "session"), **auth).json()["verified"] is False


@pytest.mark.django_db(transaction=True)
def test_concurrent_retries_add_one_inbox_message(widget):
    _, auth = create_visitor(origin_client(), widget)
    barrier = Barrier(2, timeout=8)
    body = {"client_id": str(uuid4()), "text": "A message"}

    def write():
        try:
            barrier.wait()
            return (
                origin_client()
                .post(_url(widget, "messages"), body, format="json", **auth)
                .status_code
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: write(), range(2))) == [200, 201]
    assert ChannelMessage.objects.count() == 1
    assert ChatSession.objects.get().messages_accepted == 1
