from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.roles import support_role
from config.workspace import workspace_atomic

from .models import Conversation, ConversationStatus, TicketAction, TicketEvent


class TicketConflict(ValueError):
    pass


class InvalidAssignee(ValueError):
    pass


@workspace_atomic
def change_ticket(
    conversation_id, *, actor, action, expected_updated_at, assignee=None, reason=""
):
    ticket = Conversation.objects.select_for_update().get(pk=conversation_id)
    if ticket.updated_at != expected_updated_at:
        raise TicketConflict(
            "The ticket changed. Reload it before applying this action."
        )
    if action not in TicketAction.values:
        raise ValueError("Invalid ticket action.")
    previous = ticket.status
    revision = max(timezone.now(), ticket.updated_at + timedelta(microseconds=1))
    changes = {"updated_at": revision}
    event_assignee = ""
    if action == TicketAction.REOPEN:
        if previous != ConversationStatus.RESOLVED:
            raise TicketConflict("Only resolved tickets can be reopened.")
        changes["status"] = ConversationStatus.OPEN
    elif previous not in (ConversationStatus.OPEN, ConversationStatus.PENDING):
        raise TicketConflict("This action requires an open or pending ticket.")
    elif action == TicketAction.ASSIGN:
        user = get_user_model().objects.filter(username=assignee).first()
        if user is None or support_role(user) is None:
            raise InvalidAssignee("Choose an active workspace support user.")
        if ticket.assigned_to_id == user.pk:
            raise TicketConflict("The ticket is already assigned to that user.")
        changes["assigned_to_id"] = user.pk
        event_assignee = user.get_username()
    elif action == TicketAction.UNASSIGN:
        if ticket.assigned_to_id is None:
            raise TicketConflict("The ticket is already unassigned.")
        event_assignee = ticket.assigned_to.get_username()
        changes["assigned_to_id"] = None
    elif action == TicketAction.ESCALATE:
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
            raise ValueError("Provide an escalation reason.")
        changes.update(escalated_at=revision, escalation_reason=reason.strip())
    elif action == TicketAction.RESOLVE:
        changes.update(
            status=ConversationStatus.RESOLVED, escalated_at=None, escalation_reason=""
        )

    Conversation.objects.filter(pk=ticket.pk).update(**changes)
    TicketEvent.objects.create(
        conversation=ticket,
        action=action,
        actor=actor.get_username(),
        assignee=event_assignee,
        reason=changes.get("escalation_reason", ""),
        previous_status=previous,
        status=changes.get("status", previous),
        created_at=revision,
    )
    return Conversation.objects.select_related("assigned_to").get(pk=ticket.pk)
