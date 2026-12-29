from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from ipaddress import ip_address
from threading import Barrier

import pytest
from django.core.management import call_command
from django.db import connections
from django.urls import reverse
from django.utils import timezone

from support.models import ChatRateBucket, ChatReplyJob, ChatWidget

from . import postgres_model_tests
from .test_chat_api import ORIGIN, OTHER_ORIGIN, _url, create_visitor, origin_client
from .test_chat_api import widget as widget
from .test_chat_replies import _submit
from .test_draft_api import manager as manager
from .test_draft_api import session

pytestmark = postgres_model_tests


@pytest.fixture
def fixed_window(monkeypatch):
    now = timezone.now().replace(second=15, microsecond=0)
    monkeypatch.setattr("support.chat_limits.timezone.now", lambda: now)
    return now


def test_production_requires_release_approval_and_https(widget, settings):
    settings.DJANGO_ENV = "production"
    settings.CHAT_PUBLIC_RELEASE_APPROVED = False
    address = _url(widget, "config")
    visitor = origin_client()
    assert visitor.get(address, secure=True).status_code == 404
    settings.CHAT_PUBLIC_RELEASE_APPROVED = True
    assert visitor.get(address).status_code == 404
    passed = visitor.get(address, secure=True)
    assert passed.status_code == 200
    assert passed["Referrer-Policy"] == "no-referrer"
    assert passed["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in passed["Cache-Control"]
    assert "Sec-Fetch-Site" in passed["Vary"]


def test_access_edits_revoke_credentials_even_when_original_origin_returns(
    widget, manager
):
    browser = origin_client()
    opened, auth = create_visitor(browser, widget)
    staff, csrf = session(manager)
    address = reverse("support:chat-settings-detail", args=[widget.pk])
    assert (
        staff.patch(
            address, {"revision": 0, "title": "Support"}, format="json", **csrf
        ).status_code
        == 200
    )
    assert browser.get(_url(widget, "session"), **auth).json()["id"] == opened["id"]
    assert (
        staff.patch(
            address,
            {"revision": 1, "allowed_origins": [OTHER_ORIGIN]},
            format="json",
            **csrf,
        ).status_code
        == 200
    )
    assert browser.get(_url(widget, "session"), **auth).status_code == 404
    assert (
        staff.patch(
            address, {"revision": 2, "allowed_origins": [ORIGIN]}, format="json", **csrf
        ).status_code
        == 200
    )
    assert browser.get(_url(widget, "session"), **auth).status_code == 401
    create_visitor(browser, widget)


def test_peer_limit_uses_direct_peer_or_explicit_proxy(
    widget, settings, monkeypatch, fixed_window
):
    monkeypatch.setattr("support.chat_limits.PEER_REQUESTS_PER_MINUTE", 1)
    url = _url(widget, "config")
    first = origin_client(REMOTE_ADDR="192.0.2.2")
    assert first.get(url, HTTP_X_REAL_IP="192.0.2.50").status_code == 200
    blocked = first.get(url, HTTP_X_REAL_IP="192.0.2.51")
    assert blocked.status_code == 429
    assert blocked["Retry-After"] == "45"
    assert blocked["Access-Control-Allow-Origin"] == ORIGIN
    assert "Retry-After" in blocked["Access-Control-Expose-Headers"]
    settings.CHAT_TRUSTED_PROXIES = frozenset({ip_address("192.0.2.3")})
    proxy = origin_client(REMOTE_ADDR="192.0.2.3")
    for peer in ("192.0.2.60", "192.0.2.61"):
        assert proxy.get(url, HTTP_X_REAL_IP=peer).status_code == 200
        assert proxy.get(url, HTTP_X_REAL_IP=peer).status_code == 429
    assert proxy.get(url, HTTP_X_REAL_IP="192.0.2.70, 192.0.2.71").status_code == 200
    assert proxy.get(url).status_code == 429
    assert not any(
        "192.0.2." in key
        for key in ChatRateBucket.objects.values_list("key", flat=True)
    )


def test_invalid_proof_attempts_consume_persistent_session_limit(
    widget, monkeypatch, fixed_window
):
    monkeypatch.setattr("support.chat_limits.SESSION_VERIFICATIONS_PER_MINUTE", 2)
    _, auth = create_visitor(origin_client(), widget)
    address = _url(widget, "verify")
    for peer, expected in (
        ("192.0.2.10", 400),
        ("192.0.2.11", 400),
        ("192.0.2.12", 429),
    ):
        response = origin_client(REMOTE_ADDR=peer).post(
            address,
            {"proof": "synthetic-invalid-code"},
            format="json",
            **auth,
        )
        assert response.status_code == expected


def test_widget_budgets_share_workspace_reply_cap(widget, monkeypatch, fixed_window):
    monkeypatch.setattr("support.chat_limits.WORKSPACE_REPLIES_PER_DAY", 1)
    widget.automated_replies = True
    widget.save(update_fields=["automated_replies"])
    other = ChatWidget.objects.create(
        allowed_origins=[ORIGIN], enabled=True, automated_replies=True
    )
    client = origin_client()
    for active_widget in (widget, other):
        _, auth = create_visitor(client, active_widget)
        assert (
            _submit(client, active_widget, auth, "What are your hours?").status_code
            == 201
        )
    assert ChatReplyJob.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_workspace_limit_is_shared_across_concurrent_requests(
    widget, monkeypatch, fixed_window
):
    monkeypatch.setattr("support.chat_limits.WORKSPACE_REQUESTS_PER_MINUTE", 2)
    barrier = Barrier(4, timeout=10)

    def request(index):
        try:
            barrier.wait()
            return (
                origin_client(REMOTE_ADDR=f"192.0.2.{index}")
                .get(_url(widget, "config"))
                .status_code
            )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(request, range(1, 5))) == [200, 200, 429, 429]


def test_body_encoding_and_counter_cleanup(widget, fixed_window):
    client = origin_client()
    url = _url(widget, "sessions")
    response = client.post(
        url, "{}", content_type="application/json", HTTP_CONTENT_ENCODING="gzip"
    )
    assert response.status_code == 415
    response = client.post(
        url, "{}", content_type="application/json", CONTENT_LENGTH="1000000"
    )
    assert response.status_code == 413
    ChatRateBucket.objects.create(
        key="expired", window=fixed_window - timedelta(days=3)
    )
    call_command("prune_chat_limits")
    assert not ChatRateBucket.objects.filter(key="expired").exists()
    assert ChatRateBucket.objects.exclude(key="expired").exists()
