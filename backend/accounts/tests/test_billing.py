import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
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

from accounts import billing, onboarding, stripe_test
from accounts.entitlements import effective_plan, used_seats
from accounts.models import BillingAccount, BillingReceipt, Organization
from accounts.roles import SUPPORT_MANAGER_GROUP
from config.workspace import workspace_scope

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        settings.SETTINGS_MODULE != "config.postgres_test_settings",
        reason="Requires isolated PostgreSQL",
    ),
    pytest.mark.django_db(databases=["default", "workspace_beta"], transaction=True),
]


@pytest.fixture
def setup(support_groups, settings):
    settings.STRIPE_TEST_SECRET_KEY = "sk_test_fixture"
    settings.STRIPE_TEST_WEBHOOK_SECRET = "whsec_fixture"
    settings.STRIPE_TEST_TEAM_PRICE = "price_fixture"
    org = Organization.objects.create(
        name="Example", owner_email="test@example.test", active=True
    )
    manager = get_user_model().objects.create_user("manager")
    manager.groups.add(support_groups[SUPPORT_MANAGER_GROUP])
    call_command("enable_test_billing", origin="https://alpha.example.test")
    return org, manager


class FakeStripe:
    def __init__(self):
        self.session = {}
        self.subscription = {}
        self.keys = []
        self.fail_once = False

    def request(self, method, path, *, data=None, params=None, key=None):
        if path == "checkout/sessions":
            assert method == "POST"
            assert data["line_items[0][price]"] == "price_fixture"
            assert data["subscription_data[metadata][attempt]"] == key
            assert (
                data["success_url"]
                == data["cancel_url"]
                == "https://alpha.example.test/billing"
            )
            self.keys.append(key)
            if not self.session:
                self.session = {
                    "id": "cs_test_fixture",
                    "mode": "subscription",
                    "livemode": False,
                    "client_reference_id": data["client_reference_id"],
                    "status": "open",
                    "url": "https://checkout.stripe.com/c/pay/cs_test_fixture",
                }
                self.subscription = {
                    "id": "sub_fixture",
                    "customer": "cus_fixture",
                    "metadata": {"attempt": key},
                    "status": "active",
                    "cancel_at_period_end": False,
                    "latest_invoice": {
                        "customer": "cus_fixture",
                        "livemode": False,
                        "status": "paid",
                    },
                    "items": {
                        "has_more": False,
                        "data": [
                            {
                                "quantity": 1,
                                "price": {"id": "price_fixture"},
                                "current_period_end": int(
                                    (timezone.now() + timedelta(days=30)).timestamp()
                                ),
                            }
                        ],
                    },
                }
            if self.fail_once:
                self.fail_once = False
                raise stripe_test.ProviderUnavailable
            return deepcopy(self.session)
        if path == "checkout/sessions/cs_test_fixture":
            return deepcopy(self.session)
        assert path == "subscriptions/sub_fixture"
        if method == "POST":
            self.subscription["cancel_at_period_end"] = True
        return deepcopy(self.subscription)

    def complete(self):
        self.session.update(
            status="complete", customer="cus_fixture", subscription="sub_fixture"
        )

    def event(self, kind, id, obj):
        billing.handle_event({"id": id, "type": kind, "data": {"object": obj}})


@pytest.fixture
def provider(setup, monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(stripe_test, "request", fake.request)
    return fake


def test_checkout_retry_reconcile_renewal_cancel_and_replay(provider):
    provider.fail_once = True
    with pytest.raises(stripe_test.ProviderUnavailable):
        billing.checkout()
    assert billing.checkout()["url"].startswith("https://checkout.stripe.com/")
    assert billing.checkout()["url"] == provider.session["url"]
    assert provider.keys[0] == provider.keys[1] and len(provider.keys) == 2
    assert effective_plan(billing.account()) == "starter"
    provider.complete()
    provider.event("checkout.session.completed", "evt_start", provider.session)
    assert effective_plan(billing.account()) == "team"
    invoice = {
        "customer": "cus_fixture",
        "parent": {"subscription_details": {"subscription": "sub_fixture"}},
    }
    provider.subscription["latest_invoice"]["status"] = "open"
    provider.event("invoice.payment_failed", "evt_fail", invoice)
    assert effective_plan(billing.account()) == "starter"
    provider.subscription["latest_invoice"]["status"] = "paid"
    provider.event("invoice.paid", "evt_paid", invoice)
    provider.event("invoice.payment_failed", "evt_fail", invoice)
    provider.event("invoice.payment_failed", "evt_delayed", invoice)
    assert effective_plan(billing.account()) == "team"
    assert BillingReceipt.objects.count() == 4
    provider.subscription["items"]["data"][0]["price"]["id"] = "price_other"
    assert billing.refresh()["plan"] == "starter"
    provider.subscription["items"]["data"][0]["price"]["id"] = "price_fixture"
    assert billing.cancel()["cancel_at_end"]
    assert billing.cancel()["plan"] == "team"
    BillingAccount.objects.update(paid_until=timezone.now() - timedelta(seconds=1))
    assert effective_plan(billing.account()) == "starter"


def test_seat_boundary_legacy_access_and_competing_redeemers(setup, monkeypatch):
    org, manager = setup
    sent = {}
    monkeypatch.setattr(
        onboarding, "deliver_code", lambda email, code: sent.update({email: code})
    )

    def issue(n):
        addr = f"member{n}@example.test"
        onboarding.invite_member(manager, addr, "support_agent")
        return sent[addr]

    def redeem(n):
        onboarding.redeem(
            sent[f"member{n}@example.test"],
            f"member{n}",
            "Synthetic member phrase 123!",
        )

    issue(1)
    redeem(1)
    issue(2)
    issue(3)
    barrier = Barrier(2)

    def race(n):
        try:
            barrier.wait(timeout=10)
            redeem(n)
            return True
        except onboarding.EnrollmentError:
            return False
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(race, [2, 3])) == [False, True]
    assert used_seats() == 3
    with pytest.raises(onboarding.EnrollmentError, match="seat limit"):
        issue(4)
    BillingAccount.objects.update(
        status="active", paid_until=timezone.now() + timedelta(days=1)
    )
    assert billing.summary(billing.account())["limit"] == 10
    issue(4)
    redeem(4)
    BillingAccount.objects.update(status="past_due")
    assert used_seats() == 4
    with pytest.raises(onboarding.EnrollmentError, match="seat limit"):
        issue(5)
    BillingAccount.objects.all().delete()
    issue(5)
    assert org.active


def test_manager_csrf_isolation_and_concurrent_checkout(setup, provider, settings):
    org, manager = setup
    client = APIClient(enforce_csrf_checks=True)
    url = "/api/auth/billing/"
    assert client.get(url).status_code == 403
    client.force_login(get_user_model().objects.create_user("reader"))
    assert client.get(url).status_code == 403
    client.force_login(manager)
    assert client.get(url).json()["limit"] == 3
    assert client.post(url, {"action": "checkout"}, format="json").status_code == 403
    csrf = client.get("/api/auth/csrf/").json()["csrfToken"]
    assert (
        client.post(
            url, {"action": "checkout"}, format="json", HTTP_X_CSRFTOKEN=csrf
        ).status_code
        == 200
    )
    settings.DATABASE_ROUTERS = ["config.workspace.WorkspaceDatabaseRouter"]
    settings.SUPPORT_WORKSPACE_HOSTS = {
        "alpha.test": "default",
        "beta.test": "workspace_beta",
    }
    settings.ALLOWED_HOSTS = ["alpha.test", "beta.test"]
    settings.STRIPE_WORKSPACE_WEBHOOK_SECRETS = {
        "default": "whsec_alpha",
        "workspace_beta": "whsec_beta",
    }
    assert client.get(url, HTTP_HOST="beta.test").status_code == 403
    provider.complete()
    body = json.dumps(
        {
            "livemode": False,
            "id": "evt_alpha",
            "type": "checkout.session.completed",
            "data": {"object": provider.session},
        }
    ).encode()
    stamp = str(int(time.time()))

    def notify(host, secret):
        digest = hmac.new(
            secret.encode(), stamp.encode() + b"." + body, hashlib.sha256
        ).hexdigest()
        return client.post(
            url + "webhook/",
            body,
            content_type="application/json",
            HTTP_HOST=host,
            HTTP_STRIPE_SIGNATURE=f"t={stamp},v1={digest}",
        )

    assert notify("alpha.test", "whsec_alpha").status_code == 204
    assert notify("beta.test", "whsec_alpha").status_code == 400
    assert notify("beta.test", "whsec_beta").status_code == 204
    with workspace_scope("workspace_beta"):
        other = Organization.objects.create(
            name="Other", owner_email="other@example.test", active=True
        )
        BillingAccount.objects.create(
            organization=other, return_origin="https://beta.test"
        )
        billing.prepare_checkout()
        provider.event("checkout.session.completed", "evt_other", provider.session)
        assert not billing.account().session_id
        assert not BillingReceipt.objects.exists()


def test_concurrent_checkout_creates_one_session(provider):
    gate = Barrier(2)

    def begin(_):
        try:
            gate.wait(timeout=10)
            return billing.checkout()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(begin, range(2)))
    assert results[0] == results[1] and len(provider.keys) == 1


def test_uncertain_old_attempt_requires_reconciliation(provider):
    provider.fail_once = True
    with pytest.raises(stripe_test.ProviderUnavailable):
        billing.checkout()
    BillingAccount.objects.update(started_at=timezone.now() - timedelta(days=2))
    with pytest.raises(billing.BillingConflict, match="reconciliation"):
        billing.checkout()
    call_command(
        "enable_test_billing",
        origin="https://alpha.example.test",
        recover_session="cs_test_fixture",
    )
    assert billing.checkout()["url"] == provider.session["url"]
    assert len(provider.keys) == 1


def test_stale_attempt_reset_requires_matching_id_and_age(provider):
    attempt = billing.prepare_checkout()
    options = {
        "origin": "https://alpha.example.test",
        "confirm_no_session_for_attempt": str(attempt),
    }
    with pytest.raises(CommandError):
        call_command("enable_test_billing", **options)
    BillingAccount.objects.update(started_at=timezone.now() - timedelta(days=3))
    with pytest.raises(CommandError):
        call_command(
            "enable_test_billing",
            **{**options, "confirm_no_session_for_attempt": "wrong"},
        )
    call_command("enable_test_billing", **options)
    assert billing.prepare_checkout() != attempt


def test_unpaid_initial_invoice_and_period_end_without_team(provider):
    billing.checkout()
    provider.complete()
    provider.subscription["latest_invoice"]["status"] = "open"
    assert billing.refresh()["plan"] == "starter"
    provider.subscription["status"] = "past_due"
    summary = billing.cancel()
    assert summary["paid_until"] is None and summary["cancel_at"] > timezone.now()
    provider.subscription["items"]["data"] = [None]
    with pytest.raises(stripe_test.ProviderUnavailable):
        billing.refresh()
