from datetime import timedelta
from os import getenv
from uuid import UUID, uuid4

import httpx
from django.utils import timezone

from config.workspace import workspace_atomic

from .channels import ChannelConflict, queue_channel_reply
from .inbound_email import InvalidMailbox, RecipientMismatch, normalize_email
from .models import (
    ChannelDirection,
    ChannelMessage,
    CommunicationChannel,
    Conversation,
    DeliveryStatus,
    DraftStatus,
    EmailDelivery,
    EmailMailbox,
    Message,
    MessageSender,
)

MAX_ATTEMPTS = 3
SEND_LEASE = timedelta(minutes=5)


@workspace_atomic
def queue_email_reply(draft, actor):
    existing = EmailDelivery.objects.select_related("event").filter(draft=draft).first()
    if existing is not None:
        return existing, False
    thread = draft.message.conversation
    if (
        thread.channel != CommunicationChannel.EMAIL
        or draft.status != DraftStatus.APPROVED
    ):
        raise ChannelConflict("An approved email draft is required.")
    source = ChannelMessage.objects.filter(
        message=draft.message,
        channel=CommunicationChannel.EMAIL,
        channel_account=thread.channel_account,
        direction=ChannelDirection.INBOUND,
    ).first()
    mailbox = (
        EmailMailbox.objects.filter(recipient=thread.channel_account, active=True)
        .exclude(outbound_sender="")
        .first()
    )
    if source is None or not source.sender_address or mailbox is None:
        raise ChannelConflict("Email replies are unavailable for this message.")
    recipient = normalize_email(source.sender_address)
    if recipient in {mailbox.outbound_sender, mailbox.recipient}:
        raise ChannelConflict("Email replies to the mailbox are prohibited.")
    Conversation.objects.select_for_update().get(pk=thread.pk)
    message = Message.objects.create(
        conversation=thread, sender=MessageSender.AGENT, content=draft.content
    )
    event = queue_channel_reply(message.pk)
    delivery_id = uuid4()
    domain = mailbox.outbound_sender.rsplit("@", 1)[1]
    if len(domain) > 216:
        domain = "support.invalid"
    event.internet_message_id = f"<{delivery_id}@{domain}>"
    event.sender_address = mailbox.outbound_sender
    event.save(update_fields=["internet_message_id", "sender_address"])
    Conversation.objects.filter(pk=thread.pk).update(updated_at=timezone.now())
    return EmailDelivery.objects.create(
        id=delivery_id,
        event=event,
        draft=draft,
        requested_by=actor,
        recipient=recipient,
        sender=mailbox.outbound_sender,
        subject=f"Re: {thread.subject}"[:255],
        in_reply_to=source.internet_message_id,
    ), True


def describe_delivery(draft):
    delivery = EmailDelivery.objects.select_related("event").filter(draft=draft).first()
    thread = draft.message.conversation
    available = (
        draft.status == DraftStatus.APPROVED
        and thread.channel == CommunicationChannel.EMAIL
        and ChannelMessage.objects.filter(
            message=draft.message,
            channel=CommunicationChannel.EMAIL,
            channel_account=thread.channel_account,
            direction=ChannelDirection.INBOUND,
        )
        .exclude(sender_address="")
        .exists()
        and EmailMailbox.objects.filter(recipient=thread.channel_account, active=True)
        .exclude(outbound_sender="")
        .exists()
    )
    return {
        "status": delivery.event.delivery_status if delivery else None,
        "available": available and delivery is None,
    }


def _set_status(delivery, status):
    delivery.event.delivery_status = status
    delivery.event.save(update_fields=["delivery_status"])


@workspace_atomic
def _claim(now):
    rows = EmailDelivery.objects.select_related("event__message").select_for_update(
        of=("self",), skip_locked=True
    )
    expired = (
        rows.filter(
            event__delivery_status=DeliveryStatus.SENDING,
            started_at__lte=now - SEND_LEASE,
        )
        .order_by("started_at")
        .first()
    )
    if expired is not None:
        expired.event.refresh_from_db(fields=["delivery_status"])
        if expired.event.delivery_status != DeliveryStatus.SENDING:
            expired = None
    if expired is not None:
        _set_status(expired, DeliveryStatus.UNCERTAIN)
    delivery = (
        rows.filter(
            event__delivery_status=DeliveryStatus.QUEUED, next_attempt_at__lte=now
        )
        .order_by("next_attempt_at", "id")
        .first()
    )
    if delivery is not None:
        delivery.event.refresh_from_db(fields=["delivery_status"])
        if delivery.event.delivery_status != DeliveryStatus.QUEUED:
            return None, expired is not None
        delivery.attempts += 1
        delivery.started_at = now
        delivery.save(update_fields=["attempts", "started_at"])
        _set_status(delivery, DeliveryStatus.SENDING)
    return delivery, expired is not None


def _postmark_send(client, token, delivery):
    headers = [{"Name": "Message-ID", "Value": delivery.event.internet_message_id}]
    if delivery.in_reply_to:
        headers.extend(
            {"Name": name, "Value": delivery.in_reply_to}
            for name in ("In-Reply-To", "References")
        )
    try:
        response = client.post(
            "https://api.postmarkapp.com/email",
            headers={"X-Postmark-Server-Token": token, "Accept": "application/json"},
            json={
                "From": delivery.sender,
                "To": delivery.recipient,
                "ReplyTo": delivery.event.channel_account,
                "Subject": delivery.subject,
                "TextBody": delivery.event.message.content,
                "Headers": headers,
                "Metadata": {"support_delivery": str(delivery.pk)},
            },
        )
        if response.status_code == 429:
            return DeliveryStatus.QUEUED, None
        if response.status_code in {400, 401, 403, 413, 415, 422}:
            return DeliveryStatus.FAILED, None
        if response.status_code == 200:
            payload = response.json()
            if (
                isinstance(payload, dict)
                and type(payload.get("ErrorCode")) is int
                and payload["ErrorCode"] == 0
            ):
                return DeliveryStatus.SENT, UUID(payload["MessageID"])
    except (httpx.HTTPError, AttributeError, KeyError, TypeError, ValueError):
        pass
    return DeliveryStatus.UNCERTAIN, None


@workspace_atomic
def _finish(delivery_id, status, provider_id):
    delivery = (
        EmailDelivery.objects.select_for_update(of=("self",))
        .select_related("event")
        .get(pk=delivery_id)
    )
    delivery.event.refresh_from_db(fields=["delivery_status"])
    if delivery.event.delivery_status in {
        DeliveryStatus.DELIVERED,
        DeliveryStatus.BOUNCED,
    }:
        return
    if (
        delivery.event.delivery_status == DeliveryStatus.UNCERTAIN
        and status != DeliveryStatus.SENT
    ):
        return
    if provider_id is not None:
        delivery.provider_id = provider_id
    if status == DeliveryStatus.QUEUED:
        if delivery.attempts >= MAX_ATTEMPTS:
            status = DeliveryStatus.FAILED
        else:
            delivery.next_attempt_at = timezone.now() + timedelta(
                seconds=30 * delivery.attempts
            )
    delivery.save(update_fields=["provider_id", "next_attempt_at"])
    _set_status(delivery, status)


def process_next_email(*, client=None):
    token = getenv("POSTMARK_SERVER_TOKEN", "").strip()
    if not token:
        return False
    delivery, recovered = _claim(timezone.now())
    if delivery is None:
        return recovered
    current_mailbox = EmailMailbox.objects.filter(
        recipient=delivery.event.channel_account,
        outbound_sender=delivery.sender,
        active=True,
    ).exists()
    if not current_mailbox:
        result = DeliveryStatus.FAILED, None
    elif client is not None:
        result = _postmark_send(client, token, delivery)
    else:
        with httpx.Client(timeout=10.0, trust_env=False) as transport:
            result = _postmark_send(transport, token, delivery)
    _finish(delivery.pk, *result)
    return True


@workspace_atomic
def record_email_event(mailbox, payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid delivery event.")
    kind = payload.get("RecordType")
    if kind not in ("Delivery", "Bounce"):
        raise ValueError("Unsupported delivery event.")
    address = normalize_email(
        payload.get("Recipient" if kind == "Delivery" else "Email")
    )
    provider_id = UUID(payload.get("MessageID", ""))
    metadata = payload.get("Metadata", {})
    if not isinstance(metadata, dict):
        raise ValueError("Invalid delivery metadata.")
    origin = metadata.get("support_delivery")
    if (
        not EmailMailbox.objects.select_for_update()
        .filter(pk=mailbox.pk, active=True, credential_hash=mailbox.credential_hash)
        .exists()
    ):
        raise InvalidMailbox
    rows = EmailDelivery.objects.select_related("event").select_for_update(of=("self",))
    delivery = (
        rows.filter(pk=UUID(origin)).first()
        if origin
        else rows.filter(provider_id=provider_id).first()
    )
    if delivery is None:
        return "ignored"
    delivery.event.refresh_from_db(fields=["delivery_status"])
    if (
        delivery.event.channel_account != mailbox.recipient
        or delivery.recipient != address
    ):
        raise RecipientMismatch
    if (
        delivery.provider_id not in {None, provider_id}
        or delivery.event.delivery_status
        in {DeliveryStatus.QUEUED, DeliveryStatus.FAILED}
        or rows.filter(provider_id=provider_id).exclude(pk=delivery.pk).exists()
    ):
        raise ChannelConflict("The delivery event conflicts with an existing reply.")
    delivery.provider_id = provider_id
    delivery.save(update_fields=["provider_id"])
    if kind == "Bounce" or delivery.event.delivery_status != DeliveryStatus.BOUNCED:
        _set_status(
            delivery,
            DeliveryStatus.BOUNCED if kind == "Bounce" else DeliveryStatus.DELIVERED,
        )
    return "recorded"
