import hashlib
import hmac
import json
import time
from unittest.mock import patch

import httpx
import pytest
from django.test import Client

from accounts import stripe_test


@pytest.fixture
def config(settings):
    settings.STRIPE_TEST_SECRET_KEY = "sk_test_fake"
    settings.STRIPE_TEST_WEBHOOK_SECRET = "whsec_fixture"
    settings.STRIPE_TEST_TEAM_PRICE = "price_fixture"
    return settings


def signed(body, t):
    return (
        "t="
        + str(t)
        + ",v1="
        + hmac.new(
            b"whsec_fixture", str(t).encode() + b"." + body, hashlib.sha256
        ).hexdigest()
    )


def test_signature_validation_and_webhook_boundary(config):
    body = json.dumps(
        {"id": "evt_fixture", "type": "test", "livemode": False, "data": {"object": {}}}
    ).encode()
    client = Client(enforce_csrf_checks=True)

    def send(payload, signature):
        return client.post(
            "/api/auth/billing/webhook/",
            data=payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=signature,
        )

    t = int(time.time())
    with patch("accounts.billing.handle_event") as handler:
        assert send(body, signed(body, t)).status_code == 204
        assert send(body + b" ", signed(body, t)).status_code == 400
        assert send(body, signed(body, t - 400)).status_code == 400
        live = body.replace(b"false", b"true")
        assert send(live, signed(live, t)).status_code == 400
        assert handler.call_count == 1


def test_transport_rejects_live_keys_and_objects(config, monkeypatch):
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(200, json={"livemode": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(stripe_test.httpx, "Client", lambda **kwargs: client)
    config.STRIPE_TEST_SECRET_KEY = "sk_live_fixture"
    with pytest.raises(stripe_test.ProviderUnavailable):
        stripe_test.request("GET", "subscriptions/sub_example")
    assert not calls
    config.STRIPE_TEST_SECRET_KEY = "sk_test_fixture"
    with pytest.raises(stripe_test.ProviderUnavailable):
        stripe_test.request("GET", "subscriptions/sub_example")
    assert calls[0].url.host == "api.stripe.com"


def test_checkout_request_encodes_price_and_idempotency_key(config, monkeypatch):
    from urllib.parse import parse_qs

    def handler(req):
        assert req.method == "POST" and req.url.path == "/v1/checkout/sessions"
        assert req.headers["Idempotency-Key"] == "test-attempt"
        assert req.headers["Stripe-Version"] == "2025-03-31.basil"
        assert parse_qs(req.content.decode()) == {
            "line_items[0][price]": ["price_fixture"]
        }
        return httpx.Response(200, json={"livemode": False})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(stripe_test.httpx, "Client", lambda **kwargs: client)
    stripe_test.request(
        "POST",
        "checkout/sessions",
        data={"line_items[0][price]": "price_fixture"},
        key="test-attempt",
    )
