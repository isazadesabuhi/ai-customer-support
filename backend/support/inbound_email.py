import re
from dataclasses import dataclass, field
from uuid import UUID

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Q
from django.db.models.functions import Lower

from config.workspace import workspace_atomic

from .analysis import InvalidAnalysisTarget
from .analysis_jobs import enqueue_analysis
from .analysis_limits import AnalysisLimitConfigurationError, AnalysisLimitExceeded
from .automation_actor import can_analyze_automatically
from .automation_rules import current_policy
from .channels import ChannelConflict, accept_inbound_message
from .models import (
    BODY_MAX_LENGTH,
    AnalysisJob,
    ChannelDirection,
    ChannelMessage,
    Customer,
    EmailMailbox,
)

_HEADER_ID = re.compile(r"<[!-;=?-~]+@[!-;=?-~]+>")
_CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


class InvalidMailbox(ValueError):
    pass


class RecipientMismatch(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class InboundEmail:
    event_id: str
    recipient: str
    sender: str
    name: str
    subject: str
    content: str = field(repr=False)
    internet_message_id: str = ""
    references: tuple[str, ...] = ()
    automated: bool = False


def normalize_email(value):
    if not isinstance(value, str) or not value.isascii():
        raise ValueError("Invalid email address.")
    normalized = value.strip().lower()
    try:
        validate_email(normalized)
    except ValidationError:
        raise ValueError("Invalid email address.") from None
    return normalized


def _header_ids(value):
    return [match for match in _HEADER_ID.findall(value) if len(match) <= 255]


def _label(value, default, limit):
    if not isinstance(value, str):
        return default
    return " ".join(_CONTROLS.sub("", value).split())[:limit].strip() or default


def parse_inbound_email(payload):
    if not isinstance(payload, dict):
        raise ValueError("Invalid inbound email payload.")
    raw_event_id = payload.get("MessageID")
    if not isinstance(raw_event_id, str):
        raise ValueError("Invalid email event identifier.")
    event_id = str(UUID(raw_event_id))
    recipient = normalize_email(payload.get("OriginalRecipient"))
    sender = normalize_email(payload.get("From"))
    headers = payload.get("Headers", [])
    if not isinstance(headers, list) or len(headers) > 200:
        raise ValueError("Invalid email headers.")
    values = {}
    for header in headers:
        if (
            not isinstance(header, dict)
            or not isinstance(header.get("Name"), str)
            or not isinstance(header.get("Value"), str)
        ):
            raise ValueError("Invalid email headers.")
        name, value = header["Name"].lower(), header["Value"]
        if len(name) > 128 or len(value) > 8192:
            raise ValueError("Email headers exceed the supported limits.")
        values.setdefault(name, value)
    auto_header = values.get("auto-submitted", "").partition(";")[0].strip().lower()
    auto = bool(auto_header and auto_header != "no") or values.get(
        "precedence", ""
    ).strip().lower() in {"bulk", "junk", "list"}
    content = payload.get("StrippedTextReply")
    if not isinstance(content, str) or not content.strip():
        content = payload.get("TextBody")
    if not isinstance(content, str) or not content.strip():
        content = ""
    content = _CONTROLS.sub(
        "", content.replace("\r\n", "\n").replace("\r", "\n")
    ).strip()
    if len(content) > BODY_MAX_LENGTH:
        marker = "\n\n[Message truncated]"
        content = content[: BODY_MAX_LENGTH - len(marker)] + marker
    ids = _header_ids(values.get("message-id", ""))
    reply_to = _header_ids(values.get("in-reply-to", ""))
    references = _header_ids(values.get("references", ""))
    return InboundEmail(
        event_id=event_id,
        recipient=recipient,
        sender=sender,
        name=_label(payload.get("FromName"), sender, 200),
        subject=_label(payload.get("Subject"), "Email from customer", 255),
        content=content,
        internet_message_id=ids[0] if len(ids) == 1 else "",
        references=tuple(dict.fromkeys((*reply_to[:1], *reversed(references[-20:])))),
        automated=auto,
    )


def _thread_for_email(email, customer):
    threads = dict(
        ChannelMessage.objects.filter(
            channel="email",
            channel_account=email.recipient,
            internet_message_id__in=email.references,
            message__conversation__customer=customer,
        )
        .order_by("-id")
        .values_list("internet_message_id", "message__conversation__external_thread_id")
    )
    return next(
        (threads[reference] for reference in email.references if reference in threads),
        email.event_id,
    )


@workspace_atomic
def receive_inbound_email(mailbox, email):
    if email.recipient != mailbox.recipient:
        raise RecipientMismatch
    current = (
        EmailMailbox.objects.select_for_update()
        .filter(pk=mailbox.pk, active=True)
        .first()
    )
    if (
        current is None
        or current.credential_hash != mailbox.credential_hash
        or current.recipient != mailbox.recipient
    ):
        raise InvalidMailbox
    if (
        email.automated
        or EmailMailbox.objects.filter(
            Q(recipient=email.sender) | Q(outbound_sender=email.sender),
        ).exists()
    ):
        return "ignored"
    from .models import ErasedEmailEvent

    if ErasedEmailEvent.objects.filter(
        pk=ErasedEmailEvent.key(email.recipient, email.event_id)
    ).exists():
        return "ignored"
    if not email.content:
        raise ValueError("The email has no plain-text body.")
    events = ChannelMessage.objects.filter(
        channel="email", channel_account=email.recipient, external_id=email.event_id
    )
    if (existing := events.select_related("message").first()) is not None:
        if (
            existing.direction != ChannelDirection.INBOUND
            or existing.sender_address != email.sender
            or existing.internet_message_id != email.internet_message_id
            or existing.message.content != email.content
        ):
            raise ChannelConflict("The email event identifier is already in use.")
        return "duplicate"
    customer = (
        Customer.objects.annotate(normalized_email=Lower("email"))
        .filter(normalized_email=email.sender)
        .first()
    )
    if customer is None:
        customer, _ = Customer.objects.get_or_create(
            email=email.sender, defaults={"name": email.name}
        )
    message, created = accept_inbound_message(
        channel="email",
        account=email.recipient,
        thread_id=_thread_for_email(email, customer),
        external_id=email.event_id,
        customer_id=customer.pk,
        subject=email.subject,
        content=email.content,
    )
    if not created:
        raise ChannelConflict("The email event identifier is already in use.")
    event = events.get(message=message)
    event.internet_message_id = email.internet_message_id
    event.sender_address = email.sender
    if current.analysis_actor_id is not None:
        _admit_automatic_analysis(event, message, current.analysis_actor)
    event.save(
        update_fields=[
            "internet_message_id",
            "sender_address",
            "automatic_analysis_job",
            "automatic_analysis_skip",
        ]
    )
    return "accepted"


def _admit_automatic_analysis(event, message, actor):
    if not current_policy().analyze_inbound:
        event.automatic_analysis_skip = "policy"
        return
    if not can_analyze_automatically(actor):
        event.automatic_analysis_skip = "unavailable"
        return
    try:
        result = enqueue_analysis(message, requested_by=actor, automatic=True)
    except AnalysisLimitExceeded:
        event.automatic_analysis_skip = "quota"
    except (AnalysisLimitConfigurationError, InvalidAnalysisTarget):
        event.automatic_analysis_skip = "unavailable"
    else:
        if isinstance(result, AnalysisJob):
            event.automatic_analysis_job = result
