import base64
import binascii
import json

from django.contrib.auth.hashers import check_password
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .channels import ChannelConflict
from .inbound_email import (
    InvalidMailbox,
    RecipientMismatch,
    normalize_email,
    parse_inbound_email,
    receive_inbound_email,
)
from .models import EmailMailbox
from .outbound_email import record_email_event

MAX_EMAIL_PAYLOAD = 1024 * 1024


def authenticated_mailbox(request):
    scheme, _, credential = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "basic" or not 1 <= len(credential) <= 1024:
        return None
    try:
        decoded = base64.b64decode(credential, validate=True).decode("ascii")
        username, separator, secret = decoded.partition(":")
        recipient = normalize_email(username)
    except (ValueError, UnicodeError, binascii.Error):
        return None
    if not separator or not 32 <= len(secret) <= 128:
        return None
    mailbox = EmailMailbox.objects.filter(recipient=recipient, active=True).first()
    return (
        mailbox if mailbox and check_password(secret, mailbox.credential_hash) else None
    )


def unauthorized_mailbox():
    response = JsonResponse({"detail": "Webhook authentication failed."}, status=401)
    response["WWW-Authenticate"] = 'Basic realm="Postmark webhook"'
    return response


def read_webhook_payload(request):
    if request.content_type != "application/json":
        return None, JsonResponse({"detail": "Use application/json."}, status=415)
    payload = request.read(MAX_EMAIL_PAYLOAD + 1)
    if len(payload) > MAX_EMAIL_PAYLOAD:
        return None, JsonResponse(
            {"detail": "The email event exceeds 1 MiB."}, status=413
        )
    try:
        return json.loads(payload), None
    except (ValueError, UnicodeError, RecursionError):
        return None, JsonResponse({"detail": "Invalid email event."}, status=400)


@csrf_exempt
@require_POST
@never_cache
def postmark_inbound(request):
    mailbox = authenticated_mailbox(request)
    if mailbox is None:
        return unauthorized_mailbox()
    payload, error = read_webhook_payload(request)
    if error is not None:
        return error
    try:
        result = receive_inbound_email(mailbox, parse_inbound_email(payload))
    except InvalidMailbox:
        return unauthorized_mailbox()
    except RecipientMismatch:
        return JsonResponse(
            {"detail": "The recipient is outside the authorized mailbox."}, status=403
        )
    except ChannelConflict:
        return JsonResponse(
            {"detail": "The email event conflicts with an existing message."},
            status=409,
        )
    except ValueError:
        return JsonResponse(
            {"detail": "Invalid or unsupported email event."}, status=400
        )
    return JsonResponse({"status": result})


@csrf_exempt
@require_POST
@never_cache
def postmark_delivery(request):
    mailbox = authenticated_mailbox(request)
    if mailbox is None:
        return unauthorized_mailbox()
    payload, error = read_webhook_payload(request)
    if error is not None:
        return error
    try:
        result = record_email_event(mailbox, payload)
    except InvalidMailbox:
        return unauthorized_mailbox()
    except RecipientMismatch:
        return JsonResponse(
            {"detail": "Delivery is outside the authorized mailbox."}, status=403
        )
    except ChannelConflict:
        return JsonResponse({"detail": "Conflicting delivery event."}, status=409)
    except (AttributeError, TypeError, ValueError):
        return JsonResponse({"detail": "Invalid delivery event."}, status=400)
    return JsonResponse({"status": result})
