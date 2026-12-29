from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from django.contrib.auth.models import Permission
from django.db import DatabaseError
from django.urls import reverse

from accounts.roles import SUPPORT_MANAGER_GROUP
from support import dashboard, views
from support.models import AnalysisJob, Conversation, DraftResponse

from . import postgres_model_tests

pytestmark = postgres_model_tests
NOW = datetime(2026, 12, 25, 12, tzinfo=UTC)
START = NOW - timedelta(days=30)


@pytest.fixture
def manager(django_user_model, support_groups):
    user = django_user_model.objects.create_user(username="dashboard-manager")
    user.groups.add(support_groups[SUPPORT_MANAGER_GROUP])
    return user


def test_dashboard_uses_recorded_statuses_and_event_windows(
    client, manager, conversation, message, monkeypatch
):
    monkeypatch.setattr(dashboard.timezone, "now", lambda: NOW)
    conversation.status = "pending"
    conversation.save(update_fields=["status"])
    Conversation.objects.filter(pk=conversation.pk).update(
        created_at=START - timedelta(days=1)
    )
    for status, created in (
        ("open", START),
        ("resolved", NOW),
        ("closed", START + timedelta(days=1)),
    ):
        row = Conversation.objects.create(
            customer=conversation.customer, subject="Private subject", status=status
        )
        Conversation.objects.filter(pk=row.pk).update(created_at=created)

    for finished, elapsed, status, error in (
        (START, 6, "succeeded", None),
        (NOW - timedelta(seconds=1), 12, "failed", "draft_withheld"),
        (NOW - timedelta(days=1), 90, "failed", "worker_timeout"),
        (NOW - timedelta(days=1), -5, "failed", "internal"),
        (NOW, 60, "succeeded", None),
        (START - timedelta(seconds=1), 90, "failed", "draft_withheld"),
    ):
        AnalysisJob.objects.create(
            message=message,
            conversation=conversation,
            status=status,
            started_at=finished - timedelta(seconds=elapsed),
            finished_at=finished,
            error_code=error,
        )
    AnalysisJob.objects.create(message=message, conversation=conversation)

    for reviewed, elapsed, status in (
        (START, 120, "approved"),
        (NOW - timedelta(hours=1), -6, "rejected"),
        (NOW, 15, "approved"),
        (START - timedelta(seconds=1), 20, "rejected"),
    ):
        draft = DraftResponse.objects.create(
            message=message,
            content="Private draft",
            reviewed_by=manager,
            reviewed_at=reviewed,
            status=status,
        )
        DraftResponse.objects.filter(pk=draft.pk).update(
            created_at=reviewed - timedelta(seconds=elapsed)
        )
    DraftResponse.objects.create(message=message, content="Not reviewed")

    client.force_login(manager)
    response = client.get(reverse("support:dashboard"))
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    assert response.json() == {
        "period": {"start": START.isoformat(), "end": NOW.isoformat()},
        "conversations": {
            "created": 2,
            "open": 1,
            "pending": 1,
            "resolved": 1,
            "closed": 1,
        },
        "analysis": {
            "succeeded": 1,
            "failed": 3,
            "draft_withheld": 1,
            "processing_time": {"average_seconds": 9.0, "samples": 2},
        },
        "drafts": {
            "approved": 1,
            "rejected": 1,
            "review_time": {"average_seconds": 120.0, "samples": 1},
        },
    }


def test_empty_dashboard_for_superuser(client, django_user_model):
    client.force_login(
        django_user_model.objects.create_superuser(username="board-admin")
    )
    data = client.get(reverse("support:dashboard")).json()
    assert set(data["conversations"].values()) == {0}
    assert data["analysis"]["processing_time"] == {
        "average_seconds": None,
        "samples": 0,
    }
    assert data["drafts"]["review_time"] == {"average_seconds": None, "samples": 0}


def test_dashboard_checks_role_and_current_grants_before_aggregation(
    client, manager, agent_user, support_groups, monkeypatch
):
    aggregate = Mock()
    monkeypatch.setattr(views, "support_dashboard", aggregate)
    url = reverse("support:dashboard")
    assert client.get(url).status_code == 403
    client.force_login(agent_user)
    assert client.get(url).status_code == 403
    client.force_login(manager)
    support_groups[SUPPORT_MANAGER_GROUP].permissions.remove(
        Permission.objects.get(
            content_type__app_label="support", codename="view_aianalysis"
        )
    )
    assert client.get(url).status_code == 403
    aggregate.assert_not_called()


def test_dashboard_database_failure_is_private_and_recoverable(
    client, manager, monkeypatch
):
    client.force_login(manager)
    url = reverse("support:dashboard")
    with monkeypatch.context() as patch:
        patch.setattr(
            views, "support_dashboard", Mock(side_effect=DatabaseError("Private query"))
        )
        response = client.get(url)
        assert response.status_code == 503
        assert response.json() == {
            "detail": "Dashboard data is temporarily unavailable."
        }
        assert "no-store" in response["Cache-Control"]
    assert client.get(url).status_code == 200
    assert client.post(url).status_code == 405
