import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.db import connections
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_MANAGER_GROUP
from support.models import (
    Conversation,
    DraftResponse,
    DraftStatus,
    Message,
    MessageSender,
)

from . import postgres_model_tests

pytestmark = postgres_model_tests


@pytest.fixture
def manager(django_user_model, support_groups):
    user = django_user_model.objects.create_user(username="draft-manager")
    user.groups.add(support_groups[SUPPORT_MANAGER_GROUP])
    return user


@pytest.fixture
def draft(message):
    return DraftResponse.objects.create(message=message, content="Original suggestion.")


def session(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    token = client.get(reverse("accounts:csrf")).json()["csrfToken"]
    return client, {"HTTP_X_CSRFTOKEN": token}


def draft_url(draft, *, action="detail", message=None):
    message = message or draft.message
    args = [message.conversation_id, message.pk]
    if action != "list":
        args.append(draft.pk)
    return reverse(f"support:draft-{action}", args=args)


def read_version(client, draft):
    return client.get(draft_url(draft)).json()["updated_at"]


@pytest.mark.parametrize("clock_offset", [timedelta(0), -timedelta(seconds=1)])
def test_edit_advances_revision_even_if_clock_does_not(
    draft, agent_user, manager, monkeypatch, clock_offset
):
    editor, edit_headers = session(agent_user)
    reviewer, review_headers = session(manager)
    original = read_version(reviewer, draft)
    previous_revision = draft.updated_at
    clock = previous_revision + clock_offset
    monkeypatch.setattr(timezone, "now", lambda: clock)

    edited = editor.patch(
        draft_url(draft),
        {"text": "Edited after the reviewer read it.", "expected_updated_at": original},
        format="json",
        **edit_headers,
    )
    assert edited.status_code == 200
    assert edited.json()["updated_at"] != original
    draft.refresh_from_db()
    assert draft.updated_at > previous_revision
    review = reviewer.post(
        draft_url(draft, action="review"),
        {"decision": "approved", "expected_updated_at": original},
        format="json",
        **review_headers,
    )
    assert review.status_code == 409
    draft.refresh_from_db()
    assert draft.status == DraftStatus.PENDING


@pytest.mark.parametrize("text", ["Before\x00after", "Unpaired \ud800"])
def test_draft_write_rejects_text_postgresql_cannot_store(draft, agent_user, text):
    client, headers = session(agent_user)
    response = client.patch(
        draft_url(draft),
        json.dumps({"text": text, "expected_updated_at": read_version(client, draft)}),
        content_type="application/json",
        **headers,
    )
    assert response.status_code == 400
    draft.refresh_from_db()
    assert draft.content == "Original suggestion."


def test_draft_list_is_scoped_and_paginated(draft, agent_user, message):
    other = Message.objects.create(
        conversation=message.conversation,
        sender=MessageSender.CUSTOMER,
        content="Another message.",
    )
    DraftResponse.objects.create(message=other, content="Unrelated draft.")
    newer = DraftResponse.objects.create(message=message, content="Newer draft.")
    client, _ = session(agent_user)
    response = client.get(draft_url(draft, action="list"), {"page_size": 1})
    assert response.status_code == 200
    assert response.json()["count"] == 2
    assert [item["id"] for item in response.json()["results"]] == [str(newer.pk)]
    assert response.json()["next"]
    assert {"private", "no-store"} <= set(response["Cache-Control"].split(", "))


def test_agent_can_edit_pending_draft_without_publishing_message(draft, agent_user):
    client, headers = session(agent_user)
    before = read_version(client, draft)
    response = client.patch(
        draft_url(draft),
        {
            "text": "Keep the original spacing.\nPlease confirm the address. ",
            "expected_updated_at": before,
        },
        format="json",
        **headers,
    )
    assert response.status_code == 200
    edited = response.json()
    assert edited["text"] == "Keep the original spacing.\nPlease confirm the address. "
    assert edited["status"] == "pending"
    assert edited["message_id"] == str(draft.message_id)
    assert edited["requires_human_review"] is True
    assert edited["reviewed_by_id"] is edited["reviewed_at"] is None
    assert edited["updated_at"] != before
    draft.refresh_from_db()
    assert draft.content == edited["text"]
    assert Message.objects.count() == 1


@pytest.mark.parametrize(
    "change",
    [
        {"text": 17},
        {"text": "   "},
        {"text": "x" * 10_001},
        {"text": "abc\x00def"},
        {"status": "approved"},
        {"reviewed_by_id": 100},
        {"expected_updated_at": "yesterday"},
    ],
)
def test_invalid_edits_do_not_change_draft(draft, agent_user, change):
    client, headers = session(agent_user)
    body = {
        "text": "Edited.",
        "expected_updated_at": read_version(client, draft),
    } | change
    assert (
        client.patch(draft_url(draft), body, format="json", **headers).status_code
        == 400
    )
    draft.refresh_from_db()
    assert draft.content == "Original suggestion."
    assert draft.status == DraftStatus.PENDING


@pytest.mark.parametrize("decision", [DraftStatus.APPROVED, DraftStatus.REJECTED])
def test_manager_reviews_current_revision_once(draft, manager, decision):
    client, headers = session(manager)
    body = {"decision": decision, "expected_updated_at": read_version(client, draft)}
    review_path = draft_url(draft, action="review")
    response = client.post(review_path, body, format="json", **headers)
    assert response.status_code == 200
    reviewed = response.json()
    assert reviewed["status"] == decision
    assert reviewed["requires_human_review"] is False
    assert reviewed["reviewed_by_id"] == manager.pk
    assert reviewed["reviewed_at"]
    assert reviewed["text"] == "Original suggestion."
    assert client.post(review_path, body, format="json", **headers).status_code == 409
    assert (
        client.patch(
            draft_url(draft),
            {"text": "Too late.", "expected_updated_at": reviewed["updated_at"]},
            format="json",
            **headers,
        ).status_code
        == 409
    )
    draft.refresh_from_db()
    assert draft.status == decision
    assert draft.reviewed_by_id == manager.pk
    assert Message.objects.count() == 1


def test_stale_editor_and_reviewer_cannot_change_newer_revision(
    draft, agent_user, manager
):
    editor, editor_headers = session(agent_user)
    reviewer, reviewer_headers = session(manager)
    before = read_version(editor, draft)
    edit_url = draft_url(draft)
    assert (
        editor.patch(
            edit_url,
            {"text": "Newer text.", "expected_updated_at": before},
            format="json",
            **editor_headers,
        ).status_code
        == 200
    )
    assert (
        editor.patch(
            edit_url,
            {"text": "Stale edit.", "expected_updated_at": before},
            format="json",
            **editor_headers,
        ).status_code
        == 409
    )
    assert (
        reviewer.post(
            draft_url(draft, action="review"),
            {"decision": "approved", "expected_updated_at": before},
            format="json",
            **reviewer_headers,
        ).status_code
        == 409
    )
    draft.refresh_from_db()
    assert draft.status == DraftStatus.PENDING
    assert draft.content == "Newer text."


def test_edit_and_review_require_different_grants(
    draft, agent_user, manager, support_groups
):
    editor, editor_headers = session(agent_user)
    reviewer, reviewer_headers = session(manager)
    body = {"decision": "approved", "expected_updated_at": read_version(editor, draft)}
    review_path = draft_url(draft, action="review")
    assert (
        editor.post(review_path, body, format="json", **editor_headers).status_code
        == 403
    )
    grant = Permission.objects.get(
        content_type__app_label="support", codename="review_draftresponse"
    )
    support_groups[SUPPORT_MANAGER_GROUP].permissions.remove(grant)
    assert (
        reviewer.post(review_path, body, format="json", **reviewer_headers).status_code
        == 403
    )
    draft.refresh_from_db()
    assert draft.status == DraftStatus.PENDING


def test_writes_require_csrf_and_a_version_token(draft, manager):
    client, headers = session(manager)
    body = {"decision": "approved", "expected_updated_at": read_version(client, draft)}
    assert (
        client.post(draft_url(draft, action="review"), body, format="json").status_code
        == 403
    )
    assert (
        client.patch(
            draft_url(draft),
            {
                "text": "Without CSRF.",
                "expected_updated_at": body["expected_updated_at"],
            },
            format="json",
        ).status_code
        == 403
    )
    assert (
        client.post(
            draft_url(draft, action="review"),
            {"decision": "approved"},
            format="json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        client.patch(
            draft_url(draft), {"text": "Without version."}, format="json", **headers
        ).status_code
        == 400
    )
    draft.refresh_from_db()
    assert draft.status == DraftStatus.PENDING


def test_drafts_cannot_be_accessed_through_wrong_parent(draft, manager, customer):
    other = Conversation.objects.create(customer=customer, subject="Other conversation")
    other_message = Message.objects.create(
        conversation=other,
        sender=MessageSender.CUSTOMER,
        content="Separate conversation.",
    )
    client, headers = session(manager)
    detail = draft_url(draft, message=other_message)
    decision = {
        "decision": "rejected",
        "expected_updated_at": read_version(client, draft),
    }
    assert client.get(detail).status_code == 404
    assert (
        client.post(
            draft_url(draft, action="review", message=other_message),
            decision,
            format="json",
            **headers,
        ).status_code
        == 404
    )
    invalid = reverse(
        "support:draft-detail",
        args=[draft.message.conversation_id, draft.message_id, uuid4()],
    )
    assert client.get(invalid).status_code == 404
    assert APIClient().get(draft_url(draft)).status_code == 403


@pytest.mark.django_db(transaction=True)
def test_concurrent_reviews_finalize_draft_only_once(draft, manager):
    initial, _ = session(manager)
    review_path = draft_url(draft, action="review")
    version = read_version(initial, draft)
    rendezvous = Barrier(2)

    def review(decision):
        try:
            client, headers = session(manager)
            rendezvous.wait(timeout=10)
            response = client.post(
                review_path,
                {"decision": decision, "expected_updated_at": version},
                format="json",
                **headers,
            )
            return decision, response.status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        one = executor.submit(review, "approved")
        two = executor.submit(review, "rejected")
        decisions = dict((one.result(timeout=20), two.result(timeout=20)))
    assert sorted(decisions.values()) == [200, 409]
    draft.refresh_from_db()
    assert decisions[draft.status] == 200
    assert draft.reviewed_by_id == manager.pk
