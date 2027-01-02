from dataclasses import asdict, replace
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest
from django.conf import settings
from django.contrib.auth import authenticate, login
from django.contrib.sessions.middleware import SessionMiddleware
from django.contrib.sessions.models import Session
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.roles import SUPPORT_AGENT_GROUP, SUPPORT_MANAGER_GROUP
from support.connectors import OrderBinding, TransientReadError
from support.customer_lookup import (
    OrderRecord,
    OrderSourceUnavailable,
    grant_customer_lookup_session,
    lookup_customer,
    lookup_order,
)
from support.models import Customer, CustomerAccountLink, OrderStatus, SupportOrder

from . import postgres_model_tests

pytestmark = postgres_model_tests


@pytest.fixture
def account(django_user_model, customer, settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    user = django_user_model.objects.create_user(
        username="lookup-customer", email="login@example.test", password="test-password"
    )
    link = CustomerAccountLink.objects.create(
        user=user, customer=customer, is_active=True
    )
    return user, link


@pytest.fixture
def order(customer):
    return SupportOrder.objects.create(
        customer=customer,
        reference="Order-42",
        status=OrderStatus.SHIPPED,
        status_as_of=timezone.now() - timedelta(hours=1),
    )


def _session(client, rf, user, *, grant=True):
    assert client.login(username=user.username, password="test-password")
    key = client.cookies[settings.SESSION_COOKIE_NAME].value
    if grant:
        request = _request(rf, key)
        assert grant_customer_lookup_session(request)
        request.session.save()
    return key


def _request(rf, session_key="", **data):
    request = rf.get(
        "/", data=data, HTTP_COOKIE=f"{settings.SESSION_COOKIE_NAME}={session_key}"
    )
    SessionMiddleware(lambda request: None).process_request(request)
    return request


def test_linked_account_reads_only_own_minimal_facts(rf, account, order):
    user, link = account
    other = Customer.objects.create(name="Other customer", email="other@example.test")
    SupportOrder.objects.create(
        customer=other,
        reference=order.reference,
        status=OrderStatus.CANCELLED,
        status_as_of=timezone.now(),
    )
    SupportOrder.objects.create(
        customer=other,
        reference="Other-Only",
        status=OrderStatus.DELIVERED,
        status_as_of=timezone.now(),
    )
    login_request = _request(rf)
    principal = authenticate(
        login_request, username=user.username, password="test-password"
    )
    assert principal == user
    login(login_request, principal)
    assert grant_customer_lookup_session(login_request)
    login_request.session.save()
    request = _request(
        rf,
        login_request.session.session_key,
        email=other.email,
        customer_id=str(other.pk),
    )

    assert asdict(lookup_customer(request)) == {"display_name": link.customer.name}
    found = lookup_order(request, order.reference)
    assert asdict(found) == {
        "reference": order.reference,
        "status": OrderStatus.SHIPPED,
        "status_as_of": order.status_as_of,
    }
    assert lookup_order(request, "Other-Only") is None
    assert lookup_order(request, "Missing-Order") is None
    assert lookup_order(request, order.reference.lower()) is None
    assert SupportOrder.objects.count() == 3


@pytest.mark.parametrize(
    "reason",
    [
        "anonymous",
        "unmarked",
        "inactive",
        "expired",
        "logout",
        "unlinked",
        "revoked",
        "agent",
        "manager",
        "staff",
        "superuser",
    ],
)
def test_unverified_accounts_cannot_call_source(
    reason, client, rf, account, order, support_groups
):
    user, link = account
    key = (
        ""
        if reason == "anonymous"
        else _session(client, rf, user, grant=reason != "unmarked")
    )
    if reason == "inactive":
        type(user).objects.filter(pk=user.pk).update(is_active=False)
    elif reason == "expired":
        Session.objects.filter(session_key=key).update(expire_date=timezone.now())
    elif reason == "logout":
        client.logout()
    elif reason == "unlinked":
        link.delete()
        type(user).objects.filter(pk=user.pk).update(email=order.customer.email)
    elif reason == "revoked":
        CustomerAccountLink.objects.filter(pk=link.pk).update(is_active=False)
    elif reason == "agent":
        user.groups.add(support_groups[SUPPORT_AGENT_GROUP])
    elif reason == "manager":
        user.groups.add(support_groups[SUPPORT_MANAGER_GROUP])
    elif reason == "staff":
        type(user).objects.filter(pk=user.pk).update(is_staff=True)
    elif reason == "superuser":
        type(user).objects.filter(pk=user.pk).update(is_superuser=True)

    request = _request(rf, key, email=order.customer.email, reference=order.reference)
    source = Mock()
    assert lookup_customer(request) is None
    assert lookup_order(request, order.reference, source=source) is None
    source.lookup.assert_not_called()


@pytest.mark.parametrize(
    "reference", ["", "A" * 65, "X/2", " Y", "A\n", "_AB", "é", None]
)
def test_invalid_order_reference_never_calls_source(client, rf, account, reference):
    request = _request(rf, _session(client, rf, account[0]))
    source = Mock()
    assert lookup_order(request, reference, source=source) is None
    source.lookup.assert_not_called()


@pytest.mark.parametrize(
    "outcome",
    [
        "wrong_owner",
        "wrong_reference",
        "bad_status",
        "naive_time",
        "bad_shape",
        "unavailable",
    ],
)
def test_bad_order_source_result_is_a_safe_fallback(
    outcome, client, rf, account, order, caplog
):
    request = _request(rf, _session(client, rf, account[0]))
    record = OrderRecord(
        order.customer_id, order.reference, order.status, order.status_as_of
    )
    source = Mock()
    if outcome == "wrong_owner":
        other = Customer.objects.create(
            name="Other customer", email="other@example.test"
        )
        source.lookup.return_value = replace(record, customer_id=other.pk)
    elif outcome == "wrong_reference":
        source.lookup.return_value = replace(record, reference="Wrong-Order")
    elif outcome == "bad_status":
        source.lookup.return_value = replace(record, status="private adapter payload")
    elif outcome == "naive_time":
        source.lookup.return_value = replace(record, status_as_of=datetime(2026, 12, 1))
    elif outcome == "bad_shape":
        source.lookup.return_value = asdict(record)
    else:
        source.lookup.side_effect = OrderSourceUnavailable("private adapter payload")

    assert lookup_order(request, order.reference, source=source) is None
    source.lookup.assert_called_once_with(
        customer_id=order.customer_id, reference=order.reference
    )
    assert "private adapter payload" not in caplog.text
    assert order.reference not in caplog.text


@pytest.mark.parametrize("mutation", ["link", "customer", "session", "staff_role"])
def test_rechecks_scope_after_source_returns(
    mutation, client, rf, account, order, support_groups
):
    user, link = account
    key = _session(client, rf, user)
    request = _request(rf, key)
    record = OrderRecord(
        order.customer_id, order.reference, order.status, order.status_as_of
    )

    def lookup(**kwargs):
        if mutation == "link":
            CustomerAccountLink.objects.filter(pk=link.pk).update(is_active=False)
        elif mutation == "customer":
            other = Customer.objects.create(
                name="Other account", email="other@example.test"
            )
            CustomerAccountLink.objects.filter(pk=link.pk).update(customer=other)
        elif mutation == "session":
            Session.objects.filter(session_key=key).delete()
        else:
            user.groups.add(support_groups[SUPPORT_AGENT_GROUP])
        return record

    source = Mock()
    source.lookup.side_effect = lookup
    assert lookup_order(request, order.reference, source=source) is None
    source.lookup.assert_called_once()


def test_prior_staff_session_cannot_be_reused_after_role_removal(
    client, rf, account, order, support_groups
):
    user, _ = account
    group = support_groups[SUPPORT_AGENT_GROUP]
    user.groups.add(group)
    request = _request(rf, _session(client, rf, user, grant=False))
    assert not grant_customer_lookup_session(request)
    user.groups.remove(group)
    source = Mock()
    assert lookup_customer(request) is None
    assert lookup_order(request, order.reference, source=source) is None
    source.lookup.assert_not_called()


@pytest.mark.parametrize(
    "result",
    [
        "valid",
        "malformed",
        "wrong_owner",
        "wrong_reference",
        "revoked",
        "retry_revoked",
        "unbound",
    ],
)
def test_configured_connector_uses_verified_grant(
    result, client, rf, account, order, settings, monkeypatch
):
    user, link = account
    request = _request(rf, _session(client, rf, user))
    transport = Mock()
    settings.SUPPORT_ORDER_CONNECTORS = {"default": OrderBinding("default", transport)}
    monkeypatch.setenv("SUPPORT_ORDER_TOKEN_DEFAULT", "synthetic-token")
    record = OrderRecord(
        order.customer_id, order.reference, order.status, order.status_as_of
    )

    def read(**kwargs):
        if result == "malformed":
            return {"status": "invalid"}
        if result == "wrong_owner":
            return replace(record, customer_id=order.pk)
        if result == "wrong_reference":
            return replace(record, reference="Another-order")
        if result in ("revoked", "retry_revoked"):
            CustomerAccountLink.objects.filter(pk=link.pk).update(is_active=False)
            if result == "retry_revoked":
                raise TransientReadError()
        if result == "unbound":
            settings.SUPPORT_ORDER_CONNECTORS.clear()
        return record

    transport.lookup.side_effect = read
    facts = lookup_order(request, order.reference)
    if result == "valid":
        assert facts.reference == order.reference and facts.status == order.status
    else:
        assert facts is None
    transport.lookup.assert_called_once_with(
        customer_id=order.customer_id,
        reference=order.reference,
        token="synthetic-token",
        timeout=3.0,
    )


def test_database_constraints_enforce_link_and_order_bounds(
    django_user_model, account, order
):
    user, link = account
    other_user = django_user_model.objects.create_user(username="other-account")
    other_customer = Customer.objects.create(
        name="Other customer", email="other@example.test"
    )
    assert not CustomerAccountLink(user=other_user, customer=other_customer).is_active
    order_values = {
        "customer": order.customer,
        "reference": order.reference,
        "status": order.status,
        "status_as_of": order.status_as_of,
    }
    for model, values in (
        (CustomerAccountLink, {"user": user, "customer": other_customer}),
        (CustomerAccountLink, {"user": other_user, "customer": link.customer}),
        (SupportOrder, order_values),
        (SupportOrder, {**order_values, "reference": "bad/path"}),
        (
            SupportOrder,
            {**order_values, "reference": "Other-Order", "status": "invalid"},
        ),
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            model.objects.create(**values)
