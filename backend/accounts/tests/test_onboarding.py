from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.utils import timezone
from rest_framework.test import APIClient

from accounts import onboarding
from accounts.models import MemberInvitation, Organization
from accounts.roles import support_role
from config.workspace import workspace_scope

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        settings.SETTINGS_MODULE != "config.postgres_test_settings",
        reason="Requires isolated PostgreSQL",
    ),
    pytest.mark.django_db(databases=["default", "workspace_beta"], transaction=True),
]
EMAIL = "owner@example.test"
PASSWORD = "Synthetic onboarding phrase 60!"
REDEEM = "/api/auth/invitations/redeem/"
INVITES = "/api/auth/invitations/"


@pytest.fixture
def mailbox(monkeypatch, support_groups):
    sent = {}
    monkeypatch.setattr(
        onboarding, "deliver_code", lambda email, code: sent.update({email: code})
    )
    return sent


def bootstrap():
    call_command("register_company", company="Example", verified_owner_email=EMAIL)


def fields(code, username="representative"):
    return {"code": code, "username": username, "password": PASSWORD}


def post(client, url, data):
    csrf = client.get("/api/auth/csrf/").json()["csrfToken"]
    return client.post(url, data, format="json", HTTP_X_CSRFTOKEN=csrf)


def test_lifecycle_and_role_boundaries(mailbox):
    bootstrap()
    first = mailbox[EMAIL]
    bootstrap()
    client = APIClient(enforce_csrf_checks=True)
    assert post(client, REDEEM, fields(first)).status_code == 400
    assert client.post(REDEEM, fields(mailbox[EMAIL]), format="json").status_code == 403
    assert (
        post(client, REDEEM, fields(mailbox[EMAIL], "\ufb03" * 100)).status_code == 400
    )
    assert post(client, REDEEM, fields(mailbox[EMAIL])).status_code == 201
    assert post(client, REDEEM, fields(mailbox[EMAIL])).status_code == 400
    assert not client.session.get("_auth_user_id")
    assert (
        post(
            client,
            "/api/auth/login/",
            {"username": "representative", "password": PASSWORD},
        ).status_code
        == 200
    )
    assert client.get(INVITES).json() == {"company": "Example"}
    with pytest.raises(CommandError):
        bootstrap()
    for role in ["superuser", "support_agent", "support_manager"]:
        email = role + "@example.test"
        payload = {"email": email, "role": role}
        assert client.post(INVITES, payload, format="json").status_code == 403
        response = post(client, INVITES, payload)
        if role == "superuser":
            assert response.status_code == 400
            continue
        assert response.status_code == 204 and not response.content
        public = APIClient(enforce_csrf_checks=True)
        assert (
            post(public, REDEEM, fields(mailbox[email], "representative")).status_code
            == 400
        )
        assert post(public, REDEEM, fields(mailbox[email], role)).status_code == 201
        user = get_user_model().objects.get(username=role)
        assert (
            support_role(user) == role and not user.is_staff and not user.is_superuser
        )
        if role == "support_agent":
            public.force_login(user)
            assert post(public, INVITES, payload).status_code == 403
        assert post(client, INVITES, payload).status_code == 409


def test_recovery_expiry_and_stale_issuer(mailbox, monkeypatch):
    def failed(*args):
        raise OSError("synthetic delivery error")

    with monkeypatch.context() as patch:
        patch.setattr(onboarding, "deliver_code", failed)
        with pytest.raises(CommandError, match="Issue a new invitation"):
            bootstrap()
    assert not MemberInvitation.objects.exists()
    bootstrap()
    MemberInvitation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    with pytest.raises(onboarding.EnrollmentError):
        onboarding.redeem(**fields(mailbox[EMAIL]))
    bootstrap()
    onboarding.redeem(**fields(mailbox[EMAIL]))
    issuer = get_user_model().objects.get(username="representative")
    onboarding.invite_member(issuer, "member@example.test", "support_manager")
    issuer.groups.clear()
    with pytest.raises(onboarding.EnrollmentError):
        onboarding.redeem(**fields(mailbox["member@example.test"], "member"))
    assert not get_user_model().objects.filter(username="member").exists()


def test_registration_cannot_claim_existing_workspace(mailbox):
    get_user_model().objects.create_user("existing")
    with pytest.raises(CommandError):
        bootstrap()
    assert not Organization.objects.exists()
    assert not mailbox


def test_cross_host_invitation_and_session(mailbox, settings):
    bootstrap()
    settings.DATABASE_ROUTERS = ["config.workspace.WorkspaceDatabaseRouter"]
    settings.SUPPORT_WORKSPACE_HOSTS = {
        "alpha.test": "default",
        "beta.test": "workspace_beta",
    }
    settings.ALLOWED_HOSTS = ["alpha.test", "beta.test"]
    a = APIClient(enforce_csrf_checks=True, HTTP_HOST="alpha.test")
    b = APIClient(enforce_csrf_checks=True, HTTP_HOST="beta.test")
    error = post(b, REDEEM, fields(mailbox[EMAIL]))
    assert error.status_code == 400
    assert error.json() == post(b, REDEEM, fields("a" * 43)).json()
    assert post(a, REDEEM, fields(mailbox[EMAIL])).status_code == 201
    assert (
        post(
            a, "/api/auth/login/", {"username": "representative", "password": PASSWORD}
        ).status_code
        == 200
    )
    b.cookies = a.cookies.copy()
    assert b.get(INVITES).status_code == 403
    with workspace_scope("workspace_beta"):
        assert (
            not get_user_model().objects.exists() and not Organization.objects.exists()
        )


def test_only_one_concurrent_redeemer(mailbox):
    bootstrap()
    gate = Barrier(2)

    def accept(username):
        try:
            gate.wait(timeout=10)
            onboarding.redeem(**fields(mailbox[EMAIL], username))
            return True
        except onboarding.EnrollmentError:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(accept, ["first", "second"])) == [False, True]
    assert get_user_model().objects.count() == 1
