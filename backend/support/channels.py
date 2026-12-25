from django.db import IntegrityError
from django.utils import timezone

from config.workspace import workspace_atomic

from .models import (
    BODY_MAX_LENGTH,
    ChannelDirection,
    ChannelMessage,
    CommunicationChannel,
    Conversation,
    Customer,
    DeliveryStatus,
    Message,
    MessageSender,
)


class ChannelConflict(ValueError):
    """A channel event conflicts with its existing thread or message."""


def _identifier(value, limit):
    return (
        isinstance(value, str)
        and 0 < len(value) <= limit
        and value == value.strip()
        and value.isprintable()
    )


def _replay(event, *, customer_id, thread_id, content):
    message = event.message
    if (
        event.direction != ChannelDirection.INBOUND
        or message.conversation.customer_id != customer_id
        or message.conversation.external_thread_id != thread_id
        or message.content != content
    ):
        raise ChannelConflict("The channel message identifier is already in use.")
    return message, False


def accept_inbound_message(
    *, channel, account, thread_id, external_id, customer_id, subject, content
):
    if (
        channel not in (CommunicationChannel.EMAIL, CommunicationChannel.CHAT)
        or not _identifier(account, 254)
        or not _identifier(thread_id, 255)
        or not _identifier(external_id, 255)
        or not _identifier(subject, 255)
        or not isinstance(content, str)
        or not content.strip()
        or len(content) > BODY_MAX_LENGTH
        or "\x00" in content
    ):
        raise ValueError("Invalid channel message.")
    customer_id = Customer.objects.only("pk").get(pk=customer_id).pk
    identity = {
        "channel": channel,
        "channel_account": account,
        "external_id": external_id,
    }
    events = ChannelMessage.objects.select_related("message__conversation").filter(
        **identity
    )
    try:
        with workspace_atomic():
            if (existing := events.first()) is not None:
                return _replay(
                    existing,
                    customer_id=customer_id,
                    thread_id=thread_id,
                    content=content,
                )
            thread, _ = Conversation.objects.get_or_create(
                channel=channel,
                channel_account=account,
                external_thread_id=thread_id,
                defaults={"customer_id": customer_id, "subject": subject},
            )
            thread = Conversation.objects.select_for_update().get(pk=thread.pk)
            if thread.customer_id != customer_id:
                raise ChannelConflict("The channel thread belongs to another customer.")
            if (existing := events.first()) is not None:
                return _replay(
                    existing,
                    customer_id=customer_id,
                    thread_id=thread_id,
                    content=content,
                )
            message = Message.objects.create(
                conversation=thread, sender=MessageSender.CUSTOMER, content=content
            )
            ChannelMessage.objects.create(
                **identity,
                message=message,
                direction=ChannelDirection.INBOUND,
                delivery_status=DeliveryStatus.RECEIVED,
            )
            Conversation.objects.filter(pk=thread.pk).update(updated_at=timezone.now())
            return message, True
    except IntegrityError:
        if (existing := events.first()) is None:
            raise
        return _replay(
            existing, customer_id=customer_id, thread_id=thread_id, content=content
        )


@workspace_atomic
def queue_channel_reply(message_id):
    message = Message.objects.select_related("conversation").get(pk=message_id)
    conversation = message.conversation
    if message.sender != MessageSender.AGENT or conversation.channel not in (
        CommunicationChannel.EMAIL,
        CommunicationChannel.CHAT,
    ):
        raise ValueError("An external agent reply is required.")
    event, _ = ChannelMessage.objects.get_or_create(
        message=message,
        defaults={
            "channel": conversation.channel,
            "channel_account": conversation.channel_account,
            "direction": ChannelDirection.OUTBOUND,
            "delivery_status": DeliveryStatus.QUEUED,
        },
    )
    if event.direction != ChannelDirection.OUTBOUND:
        raise ChannelConflict("The message has a conflicting channel event.")
    return event
