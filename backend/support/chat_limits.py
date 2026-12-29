from datetime import timedelta
from ipaddress import ip_address
from math import ceil

from django.conf import settings
from django.utils import timezone
from django.utils.crypto import salted_hmac

from config.workspace import workspace_atomic

from .models import ChatRateBucket

WORKSPACE_REQUESTS_PER_MINUTE = 1500
PEER_REQUESTS_PER_MINUTE = 180
PEER_WRITES_PER_MINUTE = 36
SESSION_REQUESTS_PER_MINUTE = 75
SESSION_VERIFICATIONS_PER_MINUTE = 5
WORKSPACE_REPLIES_PER_DAY = 200
COUNTER_RETENTION = timedelta(days=2)


def _address(value):
    try:
        address = ip_address(value)
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def _peer_key(request, window):
    peer = _address(request.META.get("REMOTE_ADDR", ""))
    if peer in settings.CHAT_TRUSTED_PROXIES:
        peer = _address(request.headers.get("X-Real-IP", "")) or peer
    return salted_hmac(
        "chat-rate-peer", f"{window.isoformat()}:{peer}", algorithm="sha256"
    ).hexdigest()


@workspace_atomic
def _admit(window, limits):
    rows = []
    for key, limit in limits:
        bucket, _ = ChatRateBucket.objects.select_for_update().get_or_create(
            key=key,
            window=window,
        )
        if bucket.count >= limit:
            return False
        rows.append(bucket)
    for bucket in rows:
        bucket.count += 1
    ChatRateBucket.objects.bulk_update(rows, ["count"])
    return True


def admit_visitor_request(request, now=None):
    now = now or timezone.now()
    window = now.replace(second=0, microsecond=0)
    peer = _peer_key(request, window)
    limits = [
        ("workspace", WORKSPACE_REQUESTS_PER_MINUTE),
        (f"peer:{peer[:59]}", PEER_REQUESTS_PER_MINUTE),
    ]
    if request.method not in {"GET", "OPTIONS"}:
        limits.append((f"write:{peer[:58]}", PEER_WRITES_PER_MINUTE))
    return (
        0
        if _admit(window, limits)
        else ceil((window + timedelta(minutes=1) - now).total_seconds())
    )


def admit_session_request(session_id, action, now=None):
    now = now or timezone.now()
    window = now.replace(second=0, microsecond=0)
    limits = [(f"session:{session_id}", SESSION_REQUESTS_PER_MINUTE)]
    if action == "verify":
        limits.append((f"proof:{session_id}", SESSION_VERIFICATIONS_PER_MINUTE))
    return (
        0
        if _admit(window, limits)
        else ceil((window + timedelta(minutes=1) - now).total_seconds())
    )


def reserve_workspace_reply(now=None):
    now = now or timezone.now()
    window = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return _admit(window, [("reply-day", WORKSPACE_REPLIES_PER_DAY)])
