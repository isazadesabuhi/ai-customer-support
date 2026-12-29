from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import Permission
from django.db import connections
from django.urls import reverse
from rest_framework.test import APIClient

from support.models import TicketEvent

from . import postgres_model_tests

pytestmark = postgres_model_tests


def _session(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    token = client.get(reverse("accounts:csrf")).json()["csrfToken"]
    return client, {"HTTP_X_CSRFTOKEN": token}


def test_assignment_escalation_resolution_reopen_and_audit(conversation, agent_user):
    client, csrf = _session(agent_user)
    url = reverse("support:ticket-workflow", args=[conversation.pk])
    initial = client.get(url).json()
    payload = {
        "action": "assign",
        "assignee": agent_user.username,
        "expected_updated_at": initial["updated_at"],
    }
    assert client.patch(url, payload, format="json").status_code == 403
    assigned = client.patch(url, payload, format="json", **csrf).json()
    assert assigned["assignee"] == agent_user.username
    assert client.patch(url, payload, format="json", **csrf).status_code == 409
    inbox = reverse("support:conversation-list")
    assert (
        client.get(inbox, {"queue": "mine", "channel": "workspace"}).json()["count"]
        == 1
    )

    def action(current, name, **extra):
        response = client.patch(
            url,
            {"action": name, "expected_updated_at": current["updated_at"], **extra},
            format="json",
            **csrf,
        )
        assert response.status_code == 200
        return response.json()

    escalated = action(assigned, "escalate", reason="Needs manager attention.")
    assert escalated["escalated_at"] and escalated["status"] == "open"
    assert client.get(inbox, {"queue": "escalated"}).json()["count"] == 1
    resolved = action(escalated, "resolve")
    assert resolved["status"] == "resolved" and resolved["escalated_at"] is None
    reopened = action(resolved, "reopen")
    assert reopened["status"] == "open"
    assert action(reopened, "unassign")["assignee"] is None
    assert client.get(inbox, {"queue": "unassigned"}).json()["count"] == 1
    audit = client.get(reverse("support:ticket-events", args=[conversation.pk])).json()[
        "results"
    ]
    assert [event["action"] for event in audit] == [
        "unassign",
        "reopen",
        "resolve",
        "escalate",
        "assign",
    ]
    assert audit[3]["reason"] == "Needs manager attention."
    assert all(event["actor"] == agent_user.username for event in audit)


def test_invalid_assignee_and_missing_change_permission(
    conversation, agent_user, django_user_model
):
    client, csrf = _session(agent_user)
    url = reverse("support:ticket-workflow", args=[conversation.pk])
    initial = client.get(url).json()
    visitor = django_user_model.objects.create_user(username="visitor")
    values = {
        "action": "assign",
        "assignee": visitor.username,
        "expected_updated_at": initial["updated_at"],
    }
    assert client.patch(url, values, format="json", **csrf).status_code == 400
    assert (
        client.patch(
            url, {**values, "action": "resolve"}, format="json", **csrf
        ).status_code
        == 400
    )
    agent_user.groups.get().permissions.remove(
        Permission.objects.get(codename="change_conversation")
    )
    assert client.get(url).status_code == 200
    assert (
        client.patch(
            url, {**values, "assignee": agent_user.username}, format="json", **csrf
        ).status_code
        == 403
    )
    assert not TicketEvent.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_ticket_changes_keep_one_audit_event(conversation, agent_user):
    client, _ = _session(agent_user)
    url = reverse("support:ticket-workflow", args=[conversation.pk])
    revision = client.get(url).json()["updated_at"]
    barrier = Barrier(2)

    def resolve():
        try:
            worker, csrf = _session(agent_user)
            barrier.wait(timeout=10)
            return worker.patch(
                url,
                {"action": "resolve", "expected_updated_at": revision},
                format="json",
                **csrf,
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: resolve(), range(2)))
    assert sorted(results) == [200, 409]
    assert TicketEvent.objects.get().status == "resolved"
