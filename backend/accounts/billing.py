"""Manage a workspace's Stripe test checkout and authoritative entitlement snapshot."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from config.workspace import workspace_atomic

from . import stripe_test as stripe
from .entitlements import SEAT_LIMITS, effective_plan, used_seats
from .models import BillingAccount, BillingReceipt

TERMINAL = {"starter", "expired", "canceled", "incomplete_expired"}


class BillingConflict(APIException):
    status_code = 409


def account(*, lock=False):
    rows = BillingAccount.objects
    if lock:
        rows = rows.select_for_update(of=("self",))
    result = rows.filter(organization__active=True).first()
    if not result:
        raise BillingConflict("Test billing has not been enabled for this workspace.")
    return result


def summary(row):
    plan = effective_plan(row)
    return {
        "plan": plan,
        "limit": SEAT_LIMITS[plan],
        "used": used_seats(),
        "status": row.status,
        "paid_until": row.paid_until,
        "cancel_at_end": row.cancel_at_end,
        "cancel_at": row.cancel_at,
        "can_checkout": row.status in TERMINAL or row.status == "pending",
        "can_cancel": bool(
            row.subscription_id and row.status not in TERMINAL and not row.cancel_at_end
        ),
    }


def verify_session(row, session):
    sid = session.get("id")
    if (
        not stripe.valid_id(sid, "cs_test_")
        or (row.session_id and sid != row.session_id)
        or session.get("mode") != "subscription"
        or session.get("client_reference_id") != str(row.attempt)
    ):
        raise stripe.ProviderUnavailable


def sync_subscription(row, sub):
    if (
        sub.get("id") != row.subscription_id
        or sub.get("customer") != row.customer_id
        or not isinstance(sub.get("metadata"), dict)
        or sub["metadata"].get("attempt") != str(row.attempt)
    ):
        raise stripe.ProviderUnavailable
    items = sub.get("items") or {}
    if not isinstance(items, dict) or not isinstance(items.get("data"), list):
        raise stripe.ProviderUnavailable
    lines = items.get("data") or []
    if not all(
        isinstance(item, dict) and isinstance(item.get("price"), dict) for item in lines
    ):
        raise stripe.ProviderUnavailable
    status = sub.get("status")
    if status not in {
        "active",
        "trialing",
        "incomplete",
        "past_due",
        "unpaid",
        "paused",
        "canceled",
        "incomplete_expired",
    }:
        raise stripe.ProviderUnavailable
    paid_until = None
    if status not in TERMINAL:
        if (
            len(lines) != 1
            or items.get("has_more") is not False
            or lines[0].get("quantity") != 1
            or (lines[0].get("price") or {}).get("id")
            != settings.STRIPE_TEST_TEAM_PRICE
        ):
            status = "unknown_price"
        elif status == "active":
            invoice = sub.get("latest_invoice")
            if (
                not isinstance(invoice, dict)
                or invoice.get("status") != "paid"
                or invoice.get("livemode") is not False
                or invoice.get("customer") != row.customer_id
            ):
                status = "awaiting_payment"
            else:
                end = lines[0].get("current_period_end")
                if type(end) is not int or not 0 < end < 253402300800:
                    raise stripe.ProviderUnavailable
                paid_until = datetime.fromtimestamp(end, UTC)
    row.status = status
    row.paid_until = paid_until
    row.cancel_at_end = sub.get("cancel_at_period_end") is True
    row.cancel_at = None
    if row.cancel_at_end:
        end = sub.get("cancel_at") or (
            lines[0].get("current_period_end") if lines else None
        )
        if type(end) is not int or not 0 < end < 253402300800:
            raise stripe.ProviderUnavailable
        row.cancel_at = datetime.fromtimestamp(end, UTC)
        if row.paid_until:
            row.paid_until = min(row.paid_until, row.cancel_at)


def sync(row, session=None):
    if not row.session_id and session is None:
        return
    if session is None:
        session = stripe.request("GET", "checkout/sessions/" + row.session_id)
    verify_session(row, session)
    row.session_id = session["id"]
    state = session.get("status")
    if state == "complete":
        customer = session.get("customer")
        sub = session.get("subscription")
        if (
            not stripe.valid_id(customer, "cus_")
            or not stripe.valid_id(sub, "sub_")
            or row.customer_id
            and row.customer_id != customer
            or row.subscription_id
            and row.subscription_id != sub
        ):
            raise stripe.ProviderUnavailable
        row.customer_id = customer
        row.subscription_id = sub
        sync_subscription(
            row,
            stripe.request(
                "GET", "subscriptions/" + sub, params={"expand[]": "latest_invoice"}
            ),
        )
    elif state in {"expired", "open"} and not row.subscription_id:
        row.status = "expired" if state == "expired" else "pending"
    else:
        raise stripe.ProviderUnavailable
    row.save()


@workspace_atomic
def prepare_checkout():
    row = account(lock=True)
    if row.status in TERMINAL:
        row.attempt = uuid4()
        row.started_at = timezone.now()
        row.session_id = row.subscription_id = ""
        row.status = "pending"
        row.paid_until = None
        row.cancel_at_end = False
        row.cancel_at = None
        row.save()
    if row.status != "pending":
        raise BillingConflict("This workspace already has a subscription.")
    return row.attempt


def checkout():
    if not stripe.configured():
        raise stripe.ProviderUnavailable
    attempt = prepare_checkout()  # Persist the idempotency key before any provider I/O.
    with workspace_atomic():
        row = account(lock=True)
        if row.attempt != attempt or row.status != "pending":
            raise BillingConflict("Billing changed. Refresh the billing page.")
        if row.session_id:
            data = stripe.request("GET", "checkout/sessions/" + row.session_id)
        else:
            if timezone.now() - row.started_at >= timedelta(hours=23):
                raise BillingConflict(
                    "Checkout needs operator reconciliation before retry."
                )
            dest = row.return_origin + "/billing"
            form = {
                "mode": "subscription",
                "payment_method_types[0]": "card",
                "line_items[0][price]": settings.STRIPE_TEST_TEAM_PRICE,
                "line_items[0][quantity]": "1",
                "client_reference_id": str(attempt),
                "subscription_data[metadata][attempt]": str(attempt),
                "success_url": dest,
                "cancel_url": dest,
            }
            if row.customer_id:
                form["customer"] = row.customer_id
            data = stripe.request(
                "POST", "checkout/sessions", data=form, key=str(attempt)
            )
        sync(row, data)
        if row.status == "pending":
            url = data.get("url")
            if not isinstance(url, str) or not url.startswith(
                "https://checkout.stripe.com/"
            ):
                raise stripe.ProviderUnavailable
            return {"url": url}
        return summary(row)


@workspace_atomic
def refresh():
    row = account(lock=True)
    sync(row)
    return summary(row)


@workspace_atomic
def cancel():
    row = account(lock=True)
    if not row.subscription_id or row.status in TERMINAL:
        raise BillingConflict("There is no current subscription to cancel.")
    stripe.request(
        "POST",
        "subscriptions/" + row.subscription_id,
        data={"cancel_at_period_end": "true"},
        key=f"cancel-{row.attempt}",
    )
    sync(row)
    if not row.cancel_at_end and row.status not in TERMINAL:
        raise stripe.ProviderUnavailable
    row.save()
    return summary(row)


@workspace_atomic
def handle_event(event):
    kind = event.get("type", "")
    data = event.get("data")
    obj = data.get("object") if isinstance(data, dict) else None
    if not isinstance(kind, str) or not isinstance(obj, dict):
        raise ValidationError("Invalid event.")
    row = (
        BillingAccount.objects.select_for_update(of=("self",))
        .filter(organization__active=True)
        .first()
    )
    if (
        not row
        or not row.attempt
        or BillingReceipt.objects.filter(pk=event["id"]).exists()
    ):
        return
    if kind in {"checkout.session.completed", "checkout.session.expired"}:
        if obj.get("client_reference_id") != str(row.attempt):
            return
        sid = obj.get("id")
        if (
            not stripe.valid_id(sid, "cs_test_")
            or row.session_id
            and row.session_id != sid
        ):
            return
        sync(row, stripe.request("GET", "checkout/sessions/" + sid))
    elif kind in {
        "customer.subscription.updated",
        "customer.subscription.deleted",
        "invoice.paid",
        "invoice.payment_failed",
    }:
        if not row.subscription_id or obj.get("customer") != row.customer_id:
            return
        if kind.startswith("invoice."):
            parent = obj.get("parent") or {}
            details = (
                parent.get("subscription_details") if isinstance(parent, dict) else None
            )
            sub = (
                details.get("subscription") if isinstance(details, dict) else None
            ) or obj.get("subscription")
        else:
            sub = obj.get("id")
        if sub != row.subscription_id:
            return
        sync(row)
    else:
        return
    BillingReceipt.objects.create(event_id=event["id"])
