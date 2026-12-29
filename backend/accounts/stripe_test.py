"""Small Stripe v1 test-mode transport. All provider URLs are code-owned."""

import hashlib
import hmac
import json
import re
import time

import httpx
from django.conf import settings

from config.workspace import shared_workspace_mode, workspace_database


class ProviderUnavailable(Exception):
    pass


def webhook_secret():
    if shared_workspace_mode():
        return settings.STRIPE_WORKSPACE_WEBHOOK_SECRETS.get(workspace_database(), "")
    return settings.STRIPE_TEST_WEBHOOK_SECRET


def configured():
    return (
        settings.STRIPE_TEST_SECRET_KEY.startswith("sk_test_")
        and webhook_secret().startswith("whsec_")
        and bool(re.fullmatch(r"price_[A-Za-z0-9]+", settings.STRIPE_TEST_TEAM_PRICE))
    )


def valid_id(value, prefix):
    return (
        isinstance(value, str)
        and len(value) <= 255
        and bool(re.fullmatch(prefix + r"[A-Za-z0-9_]+", value))
    )


def request(method, path, *, data=None, params=None, key=None):
    if not configured():
        raise ProviderUnavailable
    headers = {"Stripe-Version": "2025-03-31.basil"}
    if key:
        headers["Idempotency-Key"] = key
    try:
        with httpx.Client(timeout=8, trust_env=False) as client:
            response = client.request(
                method,
                "https://api.stripe.com/v1/" + path,
                auth=(settings.STRIPE_TEST_SECRET_KEY, ""),
                headers=headers,
                data=data,
                params=params,
            )
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError):
        raise ProviderUnavailable from None
    if not isinstance(result, dict) or result.get("livemode") is not False:
        raise ProviderUnavailable
    return result


def event_from_request(body, signature):
    secret = webhook_secret()
    if not configured() or len(signature) > 4096:
        raise ValueError
    fields = [v.partition("=") for v in signature.split(",")]
    times = [value for key, _, value in fields if key == "t"]
    if (
        len(times) != 1
        or not re.fullmatch(r"[0-9]{1,12}", times[0])
        or abs(time.time() - int(times[0])) > 300
    ):
        raise ValueError
    digest = hmac.new(
        secret.encode(), times[0].encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    if not any(
        key == "v1"
        and re.fullmatch(r"[0-9a-f]{64}", value)
        and hmac.compare_digest(value, digest)
        for key, _, value in fields
    ):
        raise ValueError
    event = json.loads(body)
    if (
        not isinstance(event, dict)
        or event.get("livemode") is not False
        or not valid_id(event.get("id"), "evt_")
    ):
        raise ValueError
    return event
