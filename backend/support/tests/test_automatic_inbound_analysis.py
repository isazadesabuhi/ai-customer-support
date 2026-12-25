import pytest
from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from rest_framework.test import APIClient

from support.analysis_jobs import process_next_analysis_job
from support.models import (
    AnalysisJob,
    ChannelMessage,
    DraftResponse,
    EmailDelivery,
    EmailMailbox,
)

from . import postgres_model_tests
from .test_api_message_analysis import fake_workflow as fake_workflow
from .test_inbound_email import MAILBOX, TEST_PASSWORD, URL, _basic, _payload

pytestmark = postgres_model_tests


@pytest.fixture
def auto_mailbox(agent_user):
    mailbox = EmailMailbox.objects.create(
        recipient=MAILBOX, credential_hash=make_password(TEST_PASSWORD)
    )
    call_command(
        "configure_inbound_analysis", recipient=MAILBOX, actor_id=agent_user.pk
    )
    return mailbox


def _receive(payload):
    response = APIClient().post(
        URL, payload, format="json", HTTP_AUTHORIZATION=_basic()
    )
    assert response.status_code == 200
    return response.json()["status"]


def _message_metadata(agent_client, event):
    response = agent_client.get(
        reverse("support:conversation-messages", args=[event.message.conversation_id])
    )
    return response.json()["results"][0].get("automatic_analysis")


def test_new_email_runs_one_safe_job_with_staff_status(
    auto_mailbox, agent_user, agent_client, fake_workflow
):
    payload = _payload()
    assert _receive(payload) == "accepted"
    assert _receive(payload) == "duplicate"
    assert (
        _receive(
            _payload(Headers=[{"Name": "Auto-Submitted", "Value": "auto-replied"}])
        )
        == "ignored"
    )
    job = AnalysisJob.objects.get()
    event = ChannelMessage.objects.get()
    assert job.automatic and job.requested_by_id == agent_user.pk
    assert _message_metadata(agent_client, event) == {"job_id": str(job.pk)}
    assert process_next_analysis_job()
    assert not process_next_analysis_job()
    job.refresh_from_db()
    assert job.status == "succeeded"
    assert DraftResponse.objects.get().status == "pending"
    assert not EmailDelivery.objects.exists()


@pytest.mark.parametrize("change", ["account", "role", "mailbox"])
def test_invalid_automation_authorization_prevents_provider_use(
    auto_mailbox, agent_user, change, fake_workflow
):
    assert _receive(_payload()) == "accepted"
    if change == "account":
        agent_user.is_active = False
        agent_user.save(update_fields=["is_active"])
    elif change == "role":
        agent_user.groups.clear()
    else:
        call_command("configure_inbound_analysis", recipient=MAILBOX, disable=True)
    assert process_next_analysis_job()
    job = AnalysisJob.objects.get()
    assert job.status == "failed"
    assert job.error_code == "configuration"
    fake_workflow[0].assert_not_called()
    assert not DraftResponse.objects.exists()


def test_quota_rejection_retains_inbound_message(auto_mailbox, settings, agent_client):
    settings.AI_ANALYSIS_MAX_REQUESTS_PER_DAY = 1
    assert _receive(_payload()) == "accepted"
    next_payload = _payload()
    assert _receive(next_payload) == "accepted"
    event = ChannelMessage.objects.get(external_id=next_payload["MessageID"])
    assert _message_metadata(agent_client, event) == {"reason": "quota"}
    assert AnalysisJob.objects.count() == 1


def test_unconfigured_mailbox_and_invalid_actor(auto_mailbox, reviewer, agent_client):
    with pytest.raises(CommandError, match="active support account"):
        call_command(
            "configure_inbound_analysis", recipient=MAILBOX, actor_id=reviewer.pk
        )
    call_command("configure_inbound_analysis", recipient=MAILBOX, disable=True)
    assert _receive(_payload()) == "accepted"
    assert _message_metadata(agent_client, ChannelMessage.objects.get()) is None
    assert not AnalysisJob.objects.exists()
