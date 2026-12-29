from concurrent.futures import ThreadPoolExecutor
from datetime import time
from threading import Barrier
from uuid import uuid4

import pytest
from django.db import connections
from django.urls import reverse
from rest_framework.test import APIClient

from support.chat_replies import process_next_chat_reply
from support.models import ChannelMessage, ChatReplyJob, ChatSession, Message

from . import postgres_model_tests
from .test_chat_api import _url, create_visitor, origin_client
from .test_chat_api import widget as widget
from .test_chat_replies import _doc, _submit, _transcript
from .test_chat_replies import fake_workflow as fake_workflow
from .test_chat_replies import model as model
from .test_chat_replies import ready_widget as ready_widget
from .test_draft_api import manager as manager
from .test_draft_api import session

pytestmark = postgres_model_tests


def _start(widget):
    browser = origin_client()
    _, auth = create_visitor(browser, widget)
    assert (
        _submit(browser, widget, auth, "What are your returns policies?").status_code
        == 201
    )
    chat = ChatSession.objects.get()
    staff = reverse("support:staff-chat", args=[chat.conversation_id])
    return browser, auth, chat, staff


def test_handoff_in_inbox_and_explicit_staff_reply(widget, agent_user, manager):
    browser, auth, chat, staff_url = _start(widget)
    visitor_url = _url(widget, "handoff")
    for _ in range(2):
        assert browser.post(visitor_url, {}, format="json", **auth).json() == {
            "state": "waiting",
            "available": False,
        }
    client, headers = session(agent_user)
    other, other_headers = session(manager)
    listing = client.get(reverse("support:conversation-list")).json()
    assert listing["results"][0]["chat_state"] == "waiting"
    assert APIClient().get(staff_url).status_code == 403
    assert (
        client.post(staff_url, {"action": "takeover"}, format="json").status_code == 403
    )
    assert client.get(staff_url).json()["state"] == "waiting"
    takeover = client.post(staff_url, {"action": "takeover"}, format="json", **headers)
    assert takeover.json() == {
        "state": "human",
        "can_take_over": False,
        "can_reply": True,
    }
    assert (
        other.post(
            staff_url, {"action": "takeover"}, format="json", **other_headers
        ).status_code
        == 409
    )
    body = {"action": "reply", "client_id": str(uuid4()), "text": "A staff reply"}
    assert (
        other.post(staff_url, body, format="json", **other_headers).status_code == 409
    )
    accepted = client.post(staff_url, body, format="json", **headers)
    assert accepted.status_code == 201
    assert (
        client.post(staff_url, body, format="json", **headers).json() == accepted.json()
    )
    assert (
        client.post(
            staff_url, {**body, "text": "Changed"}, format="json", **headers
        ).status_code
        == 409
    )
    Message.objects.create(
        conversation=chat.conversation, sender="agent", content="Internal draft"
    )
    assert _transcript(browser, widget, auth)[-1]["content"] == "A staff reply"
    assert client.get(staff_url).json()["results"][-1]["content"] == "A staff reply"
    chat.conversation.status = "resolved"
    chat.conversation.save(update_fields=["status"])
    assert _submit(browser, widget, auth, "One more question").status_code == 409
    assert client.get(staff_url).json()["state"] == "closed"
    assert (
        client.post(
            staff_url, {**body, "client_id": str(uuid4())}, format="json", **headers
        ).status_code
        == 409
    )


def test_disabled_and_out_of_hours_handoff(widget):
    browser, auth, _, _ = _start(widget)
    widget.handoff_enabled = False
    widget.save(update_fields=["handoff_enabled"])
    address = _url(widget, "handoff")
    assert browser.post(address, {}, format="json", **auth).status_code == 409
    widget.handoff_enabled = True
    widget.office_days = [0, 1, 2, 3, 4, 5, 6]
    widget.office_start = time(0)
    widget.office_end = time(0)
    widget.save(
        update_fields=["handoff_enabled", "office_days", "office_start", "office_end"]
    )
    assert browser.post(address, {}, format="json", **auth).status_code == 409


@pytest.mark.parametrize("during_inference", [False, True])
def test_bot_cannot_publish_after_handoff(
    ready_widget, agent_user, model, during_inference
):
    _doc("Returns.md", "chatbot_approved", agent_user)
    browser, auth, _, _ = _start(ready_widget)
    handoff = _url(ready_widget, "handoff")
    if during_inference:
        original = model.run.return_value

        def intervene(*args, **kwargs):
            assert browser.post(handoff, {}, format="json", **auth).status_code == 200
            return original

        model.run.side_effect = intervene
    else:
        assert browser.post(handoff, {}, format="json", **auth).status_code == 200
    assert process_next_chat_reply()
    assert ChatReplyJob.objects.get().status == "skipped"
    if during_inference:
        model.run.assert_called_once()
    else:
        model.run.assert_not_called()
    assert _submit(browser, ready_widget, auth, "Another question").status_code == 201
    assert ChatReplyJob.objects.count() == 1
    assert not ChannelMessage.objects.filter(direction="outbound").exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_staff_takeover_has_one_owner(widget, agent_user, manager):
    _, _, chat, uri = _start(widget)
    barrier = Barrier(2, timeout=10)

    def claim(actor):
        try:
            client, headers = session(actor)
            barrier.wait()
            return client.post(
                uri, {"action": "takeover"}, format="json", **headers
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(claim, [manager, agent_user])) == [200, 409]
    chat.refresh_from_db()
    assert chat.human_started_at
    assert chat.conversation.assigned_to_id in {agent_user.pk, manager.pk}
    assert chat.conversation.ticket_events.filter(action="assign").count() == 1
