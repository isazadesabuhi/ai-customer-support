from dataclasses import replace

import httpx
from django.urls import reverse
from django.utils import timezone

from support.analysis_jobs import process_next_analysis_job
from support.models import (
    AnalysisJob,
    AutomationAudit,
    AutomationPolicy,
    ChannelMessage,
    DraftResponse,
    EmailDelivery,
    TicketEvent,
)
from support.outbound_email import process_next_email

from . import postgres_model_tests
from .test_api_message_analysis import fake_workflow as fake_workflow
from .test_automatic_inbound_analysis import _receive
from .test_automatic_inbound_analysis import auto_mailbox as auto_mailbox
from .test_draft_api import draft_url, session
from .test_draft_api import manager as manager
from .test_inbound_email import _payload
from .test_outbound_email import _approve
from .test_outbound_email import email_draft as email_draft

pytestmark = postgres_model_tests
SETTINGS = reverse("support:automation-settings")


def test_manager_updates_require_csrf_and_revision_and_audit(manager, agent_user):
    reader, agent_headers = session(agent_user)
    admin, admin_headers = session(manager)
    defaults = admin.get(SETTINGS).json()
    assert defaults["revision"] == 0
    assert defaults["analyze_inbound"] is True
    assert defaults["require_distinct_sender"] is False
    assert reader.get(SETTINGS).status_code == 403
    assert (
        reader.patch(SETTINGS, defaults, format="json", **agent_headers).status_code
        == 403
    )
    changed = {
        **defaults,
        "route_category": "shipping",
        "route_assignee": agent_user.username,
    }
    assert admin.patch(SETTINGS, changed, format="json").status_code == 403
    assert (
        admin.patch(
            SETTINGS,
            {**changed, "route_assignee": "missing"},
            format="json",
            **admin_headers,
        ).status_code
        == 400
    )
    assert (
        admin.patch(
            SETTINGS, {**changed, "route_assignee": ""}, format="json", **admin_headers
        ).status_code
        == 400
    )
    response = admin.patch(SETTINGS, changed, format="json", **admin_headers)
    assert response.status_code == 200
    assert response.json() == {**changed, "revision": 1}
    assert (
        admin.patch(SETTINGS, changed, format="json", **admin_headers).status_code
        == 409
    )
    audit = AutomationAudit.objects.get()
    assert audit.action == "policy_updated"
    assert audit.actor == manager.username
    assert audit.details == {"before": defaults, "after": response.json()}


def test_classification_only_routes_then_escalates_and_preserves_staff(
    auto_mailbox,
    manager,
    fake_workflow,
):
    AutomationPolicy.objects.create(
        draft_automatically=False,
        route_category="shipping",
        route_assignee=manager,
        escalate_high_urgency=True,
    )
    workflow = fake_workflow[1]
    result = workflow.run.return_value
    workflow.run.return_value = replace(
        result,
        sentiment_urgency=replace(result.sentiment_urgency, urgency="high"),
        draft=None,
        safety=None,
        draft_metadata=None,
    )
    assert _receive(_payload()) == "accepted"
    first = ChannelMessage.objects.get()
    assert process_next_analysis_job()
    job = AnalysisJob.objects.get()
    assert job.status == "succeeded"
    assert workflow.run.call_args.kwargs["include_draft"] is False
    assert job.analysis.category == "shipping"
    assert not DraftResponse.objects.exists()
    ticket = first.message.conversation
    assert ticket.assigned_to_id == manager.pk
    assert ticket.escalated_at
    assert list(
        TicketEvent.objects.order_by("created_at").values_list("action", flat=True)
    ) == ["assign", "escalate"]
    assert (
        _receive(
            _payload(
                Headers=[{"Name": "In-Reply-To", "Value": "<original@example.test>"}]
            )
        )
        == "accepted"
    )
    assert process_next_analysis_job()
    assert TicketEvent.objects.count() == 2
    decision = AutomationAudit.objects.order_by("id").last()
    assert decision.details["routing"] == "already_assigned"
    assert decision.details["escalation"] == "already_escalated"


def test_disabled_policy_stops_admission_and_queued_automation(
    auto_mailbox, fake_workflow
):
    assert _receive(_payload()) == "accepted"
    AutomationPolicy.objects.create(analyze_inbound=False)
    payload = _payload()
    assert _receive(payload) == "accepted"
    assert (
        ChannelMessage.objects.get(
            external_id=payload["MessageID"]
        ).automatic_analysis_skip
        == "policy"
    )
    assert process_next_analysis_job()
    assert AnalysisJob.objects.get().error_code == "configuration"
    fake_workflow[0].assert_not_called()


def test_resolved_tickets_and_unavailable_assignees_are_preserved(
    auto_mailbox,
    manager,
    fake_workflow,
):
    AutomationPolicy.objects.create(route_category="shipping", route_assignee=manager)
    for closed in (True, False):
        event = _payload()
        assert _receive(event) == "accepted"
        ticket = ChannelMessage.objects.get(
            external_id=event["MessageID"]
        ).message.conversation
        if closed:
            ticket.status = "resolved"
            ticket.save(update_fields=["status"])
        else:
            manager.is_active = False
            manager.save(update_fields=["is_active"])
        assert process_next_analysis_job()
        ticket.refresh_from_db()
        assert ticket.assigned_to_id is None
    assert not TicketEvent.objects.exists()
    assert [
        audit.details["routing"] for audit in AutomationAudit.objects.order_by("id")
    ] == ["ticket_inactive", "assignee_unavailable"]


def test_stricter_policy_blocks_dispatch_and_allows_distinct_sender(
    email_draft, manager, agent_user
):
    _approve(email_draft, manager)
    reviewer_client, reviewer_headers = session(manager)
    sender_client, sender_headers = session(agent_user)
    path = draft_url(email_draft, action="send")
    assert (
        reviewer_client.post(path, {}, format="json", **reviewer_headers).status_code
        == 202
    )
    AutomationPolicy.objects.create(require_distinct_sender=True)
    requests = []

    def provide(request):
        requests.append(request)
        return httpx.Response(422)

    with httpx.Client(transport=httpx.MockTransport(provide)) as client:
        assert process_next_email(client=client)
        assert requests == []
        assert EmailDelivery.objects.get().approval_blocked
        assert AutomationAudit.objects.get().action == "email_blocked"
        assert reviewer_client.get(path).json() == {
            "status": "approval_required",
            "available": False,
        }
        assert (
            reviewer_client.post(
                path, {}, format="json", **reviewer_headers
            ).status_code
            == 409
        )
        assert sender_client.get(path).json() == {
            "status": "approval_required",
            "available": True,
        }
        assert (
            sender_client.post(path, {}, format="json", **sender_headers).status_code
            == 202
        )
        assert process_next_email(client=client)
    assert len(requests) == 1
    delivery = EmailDelivery.objects.get()
    assert delivery.requested_by_id == agent_user.pk
    assert delivery.started_at <= timezone.now()
    assert delivery.attempts == 1
