from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import connections
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from support.models import (
    ChatSession,
    Conversation,
    CustomerFeedback,
    FeedbackInvitation,
)
from support.ticket_workflow import change_ticket

from . import postgres_model_tests
from .test_chat_api import _url, create_visitor, origin_client
from .test_chat_api import widget as widget
from .test_chat_replies import _submit
from .test_draft_api import manager as manager
from .test_draft_api import session

pytestmark = postgres_model_tests
PUBLIC = reverse("support:customer-feedback")


def _email(customer):
    return Conversation.objects.create(
        customer=customer,
        subject="Email ticket",
        channel="email",
        channel_account="support@example.test",
        external_thread_id=str(uuid4()),
    )


def _ticket_action(ticket, user, action):
    ticket.refresh_from_db()
    return change_ticket(
        ticket.pk, actor=user, action=action, expected_updated_at=ticket.updated_at
    )


def _staff(ticket):
    return reverse("support:staff-feedback", args=[ticket.pk])


def _proof(ticket, user):
    client, csrf = session(user)
    issued = client.post(_staff(ticket), {}, format="json", **csrf)
    assert issued.status_code == 201
    return issued.json()["proof"]


def _customer_submit(proof, rating=4, comment="", **overrides):
    client = APIClient(enforce_csrf_checks=True, HTTP_ORIGIN="http://testserver")
    return client.post(
        PUBLIC,
        {"proof": proof, "rating": rating, "comment": comment},
        format="json",
        **overrides,
    )


def test_email_feedback_requires_resolution_and_keeps_proof_and_comments_private(
    customer, agent_user
):
    ticket = _email(customer)
    staff, csrf = session(agent_user)
    path = _staff(ticket)
    assert staff.post(path, {}, format="json", **csrf).status_code == 409
    _ticket_action(ticket, agent_user, "resolve")
    assert APIClient().post(path, {}, format="json").status_code == 403
    assert staff.post(path, {}, format="json").status_code == 403
    proof = _proof(ticket, agent_user)
    assert FeedbackInvitation.objects.get().proof_digest != proof
    assert _customer_submit(proof, rating=True).status_code == 400
    assert _customer_submit(proof, comment="x" * 1001).status_code == 400
    assert (
        _customer_submit(proof, HTTP_ORIGIN="https://other.example.test").status_code
        == 404
    )
    first = _customer_submit(proof, rating=5, comment=" Private feedback ")
    assert first.status_code == 201 and first.json() == {"submitted": True}
    assert "no-store" in first["Cache-Control"]
    assert b"Private feedback" not in first.content
    assert (
        _customer_submit(proof, rating=5, comment="Private feedback").status_code == 200
    )
    assert _customer_submit(proof, rating=1).status_code == 409
    assert CustomerFeedback.objects.count() == 1
    assert staff.get(path).json() == {"available": False, "submitted": True}


def test_expiry_replacement_and_reopening_invalidate_old_links(customer, agent_user):
    ticket = _ticket_action(_email(customer), agent_user, "resolve")
    expired = _proof(ticket, agent_user)
    FeedbackInvitation.objects.update(expires_at=timezone.now())
    assert _customer_submit(expired).status_code == 404
    first = _proof(ticket, agent_user)
    replaced = _proof(ticket, agent_user)
    assert _customer_submit(first).status_code == 404
    _ticket_action(ticket, agent_user, "reopen")
    assert _customer_submit(replaced).status_code == 404
    _ticket_action(ticket, agent_user, "resolve")
    assert _customer_submit(replaced).status_code == 404
    assert _customer_submit(_proof(ticket, agent_user)).status_code == 201


def test_chat_feedback_is_session_bound_and_reported_separately(
    widget, customer, manager, agent_user
):
    visitor = origin_client()
    _, first_auth = create_visitor(visitor, widget)
    _, second_auth = create_visitor(visitor, widget)
    for auth in (first_auth, second_auth):
        assert _submit(visitor, widget, auth, "Support question").status_code == 201
    ticket = ChatSession.objects.order_by("created_at", "pk").first().conversation
    _ticket_action(ticket, agent_user, "resolve")
    history = visitor.get(_url(widget, "messages"), **first_auth).json()
    assert history["feedback"] == {"available": True, "submitted": False}
    address = _url(widget, "feedback-token")
    assert visitor.post(address, {}, format="json", **second_auth).status_code == 409
    proof = visitor.post(address, {}, format="json", **first_auth).json()["proof"]
    assert _customer_submit(proof).status_code == 404
    assert (
        visitor.post(
            _url(widget, "feedback"),
            {"proof": proof, "rating": 5},
            format="json",
            **second_auth,
        ).status_code
        == 404
    )
    assert (
        visitor.post(
            _url(widget, "feedback"),
            {"proof": proof, "rating": 5},
            format="json",
            **first_auth,
        ).status_code
        == 201
    )
    assert visitor.get(_url(widget, "messages"), **first_auth).json()["feedback"] == {
        "available": False,
        "submitted": True,
    }

    email = _ticket_action(_email(customer), agent_user, "resolve")
    public = _proof(email, agent_user)
    assert (
        _customer_submit(public, rating=2, comment="Not for analytics").status_code
        == 201
    )
    _proof(_ticket_action(_email(customer), agent_user, "resolve"), agent_user)
    viewer, _ = session(manager)
    report = viewer.get(reverse("support:chat-analytics"))
    assert report.json()["feedback"] == {
        "chat": {
            "response_rate": {"numerator": 1, "denominator": 1, "percent": 100},
            "csat": {"numerator": 1, "denominator": 1, "percent": 100},
        },
        "email": {
            "response_rate": {"numerator": 1, "denominator": 2, "percent": 50},
            "csat": {"numerator": 0, "denominator": 1, "percent": 0},
        },
    }
    assert b"Not for analytics" not in report.content


@pytest.mark.django_db(transaction=True)
def test_concurrent_feedback_retry_records_one_rating(customer, agent_user):
    ticket = _ticket_action(_email(customer), agent_user, "resolve")
    proof = _proof(ticket, agent_user)
    barrier = Barrier(2, timeout=10)

    def submit(_):
        try:
            barrier.wait()
            return _customer_submit(proof).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, [1, 2])) == [200, 201]
    assert CustomerFeedback.objects.count() == 1
