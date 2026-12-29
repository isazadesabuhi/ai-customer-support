from django.contrib.auth import get_user_model

from accounts.roles import CHANGE_CONVERSATION, support_role
from config.workspace import workspace_atomic

from .models import (
    AutomationAudit,
    AutomationPolicy,
    Conversation,
    ConversationStatus,
    TicketAction,
    Urgency,
)
from .ticket_workflow import InvalidAssignee, change_ticket


class PolicyConflict(ValueError):
    pass


def current_policy():
    return (
        AutomationPolicy.objects.select_related("route_assignee").first()
        or AutomationPolicy()
    )


def policy_settings(policy):
    return {
        "revision": policy.revision,
        "analyze_inbound": policy.analyze_inbound,
        "draft_automatically": policy.draft_automatically,
        "escalate_high_urgency": policy.escalate_high_urgency,
        "require_distinct_sender": policy.require_distinct_sender,
        "route_category": policy.route_category,
        "route_assignee": policy.route_assignee.get_username()
        if policy.route_assignee
        else "",
    }


def _record(policy, action, actor, details):
    AutomationAudit.objects.create(
        policy_revision=policy.revision,
        action=action,
        actor=actor.get_username() if actor else "",
        details=details,
    )


@workspace_atomic
def update_policy(actor, *, revision, route_assignee, **settings):
    policy, _ = AutomationPolicy.objects.select_for_update().get_or_create(pk=1)
    if revision != policy.revision:
        raise PolicyConflict
    before = policy_settings(policy)
    user = None
    if route_assignee:
        user = get_user_model().objects.filter(username=route_assignee).first()
        if user is None or support_role(user) is None:
            raise InvalidAssignee("Choose the username of an active support user.")
    for key, value in settings.items():
        setattr(policy, key, value)
    policy.route_assignee = user
    policy.revision += 1
    policy.save()
    after = policy_settings(policy)
    _record(policy, "policy_updated", actor, {"before": before, "after": after})
    return after


def apply_analysis_rules(policy, job, result):
    """Apply policy during the transaction that finalizes a successful analysis."""
    actor = job.requested_by
    routing = "not_matched"
    escalation = "not_matched"
    matches_route = policy.route_category == result.analysis.category
    matches_escalation = (
        policy.escalate_high_urgency and result.analysis.urgency == Urgency.HIGH
    )
    if matches_route or matches_escalation:
        ticket = Conversation.objects.select_for_update().get(pk=job.conversation_id)
        if not actor.has_perm(CHANGE_CONVERSATION):
            routing = escalation = "permission_denied"
        elif ticket.status not in {ConversationStatus.OPEN, ConversationStatus.PENDING}:
            routing = escalation = "ticket_inactive"
        else:
            if matches_route:
                assignee = policy.route_assignee
                if ticket.assigned_to_id:
                    routing = "already_assigned"
                elif assignee is None or support_role(assignee) is None:
                    routing = "assignee_unavailable"
                else:
                    try:
                        ticket = change_ticket(
                            ticket.pk,
                            actor=actor,
                            action=TicketAction.ASSIGN,
                            expected_updated_at=ticket.updated_at,
                            assignee=assignee.get_username(),
                        )
                    except InvalidAssignee:
                        routing = "assignee_unavailable"
                    else:
                        routing = "assigned"
            if matches_escalation:
                if ticket.escalated_at is not None:
                    escalation = "already_escalated"
                else:
                    change_ticket(
                        ticket.pk,
                        actor=actor,
                        action=TicketAction.ESCALATE,
                        expected_updated_at=ticket.updated_at,
                        reason="High urgency from automatic message analysis.",
                    )
                    escalation = "escalated"
    _record(
        policy,
        "analysis_completed",
        actor,
        {
            "job_id": str(job.pk),
            "conversation_id": str(job.conversation_id),
            "category": result.analysis.category,
            "routing": routing,
            "escalation": escalation,
            "draft_created": result.draft is not None,
        },
    )


def approval_allows_send(policy, draft, actor_id):
    return not policy.require_distinct_sender or (
        actor_id is not None and draft.reviewed_by_id != actor_id
    )


def record_blocked_delivery(policy, delivery):
    _record(
        policy,
        "email_blocked",
        delivery.requested_by,
        {
            "delivery_id": str(delivery.pk),
            "reason": "distinct_sender_required",
        },
    )
