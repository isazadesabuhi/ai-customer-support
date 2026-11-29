from django.db.models import Q

from ai.conversation_context import (
    MAX_HISTORY_CHARACTERS,
    MAX_HISTORY_TURNS,
    ConversationHistory,
    ConversationTurn,
)

from .models import Message, MessageSender


def load_conversation_history(target: Message) -> ConversationHistory:
    """Load a bounded chronological suffix before the authorized target."""
    earlier_turns = (
        Message.objects.filter(
            Q(created_at__lt=target.created_at)
            | Q(created_at=target.created_at, id__lt=target.pk),
            conversation_id=target.conversation_id,
            sender__in=(MessageSender.CUSTOMER, MessageSender.AGENT),
            created_at__lte=target.created_at,
        )
        .order_by("-created_at", "-id")
        .values_list("sender", "content")[:MAX_HISTORY_TURNS]
    )
    newest_first = []
    remaining = MAX_HISTORY_CHARACTERS
    for sender, content in earlier_turns:
        if len(content) > remaining:
            break
        newest_first.append(ConversationTurn(sender, content))
        remaining -= len(content)
    return tuple(reversed(newest_first))
