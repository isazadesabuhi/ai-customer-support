import json
from datetime import timedelta
from io import StringIO
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from support import models as m
from support.analysis_jobs import enqueue_analysis
from support.company_usage import usage_report
from support.connectors import OrderBinding, TransientReadError
from support.customer_lookup import OrderRecord, lookup_order
from support.document_ingestion import ingest_document

from . import postgres_model_tests
from .test_customer_lookup import _request, _session
from .test_customer_profiles import signed_session
from .test_inbound_email import MAILBOX, URL, _basic, _payload
from .test_inbound_email import mailbox as mailbox

pytestmark = [mark for mark in postgres_model_tests if mark.name != "django_db"] + [
    pytest.mark.django_db(transaction=True)
]


def command(action, *args):
    return call_command("workspace_privacy", action, *args, stdout=StringIO())


def configure(version=1, *options):
    command(
        "configure",
        "--version",
        str(version),
        "--owner",
        "synthetic-operator",
        *options,
    )


@pytest.fixture
def operator(agent_user):
    agent_user.user_permissions.add(
        *Permission.objects.filter(
            codename__in=("export_customer_data", "erase_privacy_data")
        )
    )
    return signed_session(agent_user)


def new_case(operator, name, pk):
    client, headers = operator
    return client.post(
        reverse("support:privacy-" + name, args=[pk]),
        {"case_id": str(uuid4()), "identity_verified": True},
        format="json",
        **headers,
    )


def confirm(operator, preview):
    client, headers = operator
    return client.post(
        reverse("support:privacy-operation", args=[preview["operation_id"]]),
        {"confirm": True},
        format="json",
        **headers,
    )


def test_export_requires_policy_authority_and_verified_case(
    operator, agent_user, customer, conversation
):
    assert new_case(operator, "export", customer.pk).status_code == 409
    configure()
    url = reverse("support:privacy-export", args=[customer.pk])
    client, headers = operator
    assert client.post(url, {}, format="json").status_code == 403
    assert client.post(url, {}, format="json", **headers).status_code == 400
    assert APIClient().get(url).status_code == 403
    visible = m.Message.objects.create(
        conversation=conversation, sender="customer", content="customer-visible"
    )
    m.ChannelMessage.objects.create(
        message=visible,
        channel="email",
        channel_account=MAILBOX,
        external_id=str(uuid4()),
        direction="inbound",
        delivery_status="received",
    )
    m.Message.objects.create(
        conversation=conversation, sender="agent", content="private-note"
    )
    result = new_case(operator, "export", customer.pk)
    assert result.status_code == 200 and "no-store" in result["Cache-Control"]
    assert "customer-visible" in str(result.content) and "private-note" not in str(
        result.content
    )
    assert result.json()["counts"]["messages"] == 1
    op = m.PrivacyOperation.objects.get(pk=result.json()["operation_id"])
    assert op.created_at <= op.finished_at
    assert not m.PrivacyOperation.objects.filter(
        counts__icontains="customer-visible"
    ).exists()
    agent_user.user_permissions.clear()
    assert new_case(operator, "export", customer.pk).status_code == 403
    assert (
        client.get(
            reverse("support:privacy-operation", args=[result.json()["operation_id"]])
        ).status_code
        == 403
    )


def test_connector_customer_privacy_disposition(
    operator, customer, client, rf, django_user_model, settings, monkeypatch
):
    configure()
    user = django_user_model.objects.create_user(
        username="connector-customer", password="test-password"
    )
    m.CustomerAccountLink.objects.create(user=user, customer=customer, is_active=True)
    session_key = _session(client, rf, user)
    transport = Mock()
    binding = OrderBinding("default", transport)
    settings.SUPPORT_ORDER_CONNECTORS = {"default": binding}
    monkeypatch.setenv("SUPPORT_ORDER_TOKEN_DEFAULT", "synthetic-provider-secret")
    external = OrderRecord(
        customer.pk, "External-42", m.OrderStatus.SHIPPED, timezone.now()
    )
    transport.lookup.side_effect = [TransientReadError(), external]
    assert (
        lookup_order(_request(rf, session_key), external.reference).reference
        == external.reference
    )
    assert transport.lookup.call_count == 2
    assert not customer.orders.exists()

    # A provider may retain copies even after the operator removes its binding.
    settings.SUPPORT_ORDER_CONNECTORS.clear()
    exported = new_case(operator, "export", customer.pk)
    assert exported.status_code == 200
    assert exported.json()["data"]["orders"] == []
    assert "external_order_connector_records" in exported.json()["omissions"]
    assert external.reference.encode() not in exported.content
    assert b"synthetic-provider-secret" not in exported.content
    preview = new_case(operator, "customer-erasure", customer.pk)
    assert preview.status_code == 201
    assert "external_order_connector_records" in preview.json()["requires_review"]
    erased = confirm(operator, preview.json())
    assert erased.status_code == 200
    assert erased.json()["status"] == "local_completed"
    assert "external_order_connector_records" in erased.json()["requires_review"]

    settings.SUPPORT_ORDER_CONNECTORS["default"] = binding
    assert lookup_order(_request(rf, session_key), external.reference) is None
    assert len(transport.mock_calls) == 2


def test_customer_preview_rollback_replay_and_accounting(
    operator, agent_user, message, customer
):
    configure()
    job = enqueue_analysis(message, requested_by=agent_user)
    m.AIStageExecution.objects.create(
        job=job, stage="classification", duration_ms=1, output_tokens=7
    )
    audit = m.AutomationAudit.objects.create(
        actor="worker",
        action="analysis_completed",
        policy_revision=1,
        details={
            "job_id": str(job.pk),
            "conversation_id": str(message.conversation_id),
            "category": "shipping",
        },
    )
    before = usage_report(timezone.now().date())
    old = new_case(operator, "customer-erasure", customer.pk).json()
    m.Message.objects.filter(pk=message.pk).update(content="Changed after preview")
    assert confirm(operator, old).status_code == 409
    current = new_case(operator, "customer-erasure", customer.pk).json()
    with patch.object(
        m.PrivacyRecoveryRecord.objects, "create", side_effect=IntegrityError("private")
    ):
        assert confirm(operator, current).status_code == 503
    assert (
        m.Customer.objects.filter(pk=customer.pk).exists()
        and m.Message.objects.filter(pk=message.pk).exists()
    )
    first = confirm(operator, current)
    assert first.status_code == 200 and first.json()["status"] == "local_completed"
    assert confirm(operator, current).json() == first.json()
    assert confirm(operator, old).status_code == 409
    assert not m.Customer.objects.filter(pk=customer.pk).exists()
    assert not m.AIUsageAdmission.objects.filter(pk=job.pk).exists()
    assert usage_report(timezone.now().date()) == before
    audit.refresh_from_db()
    assert audit.details == {"category": "shipping"}


def test_erased_inbound_event_cannot_recreate_customer(operator, mailbox):
    configure()
    client = APIClient()
    event = _payload()

    def deliver():
        return client.post(
            URL, event, format="json", HTTP_AUTHORIZATION=_basic()
        ).json()

    assert deliver() == {"status": "accepted"}
    plan = new_case(operator, "customer-erasure", m.Customer.objects.get().pk).json()
    assert confirm(operator, plan).status_code == 200
    assert deliver() == {"status": "ignored"} and not m.Customer.objects.exists()


def test_document_erasure_and_recovery_manifest(operator, agent_user, tmp_path):
    configure()
    doc, _ = ingest_document(
        filename="original.md",
        content="Synthetic private text.",
        uploaded_by=agent_user,
    )
    key = doc.pk
    plan = new_case(operator, "document-erasure", key).json()
    assert plan["counts"]["passages"] > 0
    configure(2)
    assert confirm(operator, plan).status_code == 409
    assert (
        confirm(
            operator, new_case(operator, "document-erasure", key).json()
        ).status_code
        == 200
    )
    file = tmp_path / "recovery"
    command("save-receipts", str(file))
    original_stamp = m.PrivacyRecoveryRecord.objects.get().erased_at
    m.PrivacyRecoveryRecord.objects.all().delete()
    # Model the restored source, then replay twice. The separate physical
    # pg_dump/pg_restore exercise is recorded in the task tracker.
    doc.save(force_insert=True)
    for _ in range(2):
        command("replay-receipts", str(file), "--isolated-restore")
        assert not m.KnowledgeDocument.objects.filter(pk=key).exists()
        assert m.PrivacyRecoveryRecord.objects.get().erased_at == original_stamp
    file.write_text("invalid", encoding="ascii")
    with pytest.raises(CommandError):
        command("replay-receipts", str(file), "--isolated-restore")


def test_retention_fixed_cutoff_version_and_replay():
    stamp = timezone.now()
    args = ("--version", "1", "--as-of", stamp.isoformat())
    assert json.loads(command("preview-retention", *args)) == {"enabled": False}
    configure(1, "--expired-proof-days", "7")
    widget = m.ChatWidget.objects.create()
    limit = stamp - timedelta(days=7)
    for index, expires in enumerate((limit, limit + timedelta(seconds=1))):
        m.ChatSession.objects.create(
            widget=widget,
            origin="https://example.test",
            expires_at=stamp,
            token_digest=str(index),
            proof_digest="private-proof",
            proof_expires_at=expires,
        )
    result = json.loads(command("preview-retention", *args))
    assert result["categories"]["expired_proofs"]["batch"] == 1
    for expected in (1, 0):
        result = json.loads(
            command("apply-retention", *args, "--actor", "test-operator")
        )
        assert result["categories"]["expired_proofs"]["batch"] == expected
        op = m.PrivacyOperation.objects.get(pk=result["operation_id"])
        assert op.created_at <= op.finished_at
    assert m.ChatSession.objects.filter(proof_digest="private-proof").count() == 1
    configure(2)
    with pytest.raises(CommandError):
        command("apply-retention", *args, "--actor", "test-operator")


def test_retention_of_closed_customers_and_withdrawn_documents(agent_user):
    stamp = timezone.now()
    old = stamp - timedelta(days=20)
    held = m.Customer.objects.create(name="Held", email="held@example.test")
    eligible = m.Customer.objects.create(name="Expired", email="expired@example.test")
    active = m.Customer.objects.create(name="Open", email="open@example.test")
    m.Customer.objects.update(created_at=old, updated_at=old)
    m.Conversation.objects.create(customer=active, subject="Active ticket")
    m.Conversation.objects.create(customer=eligible, subject="Closed", status="closed")
    m.Conversation.objects.update(created_at=old, updated_at=old)
    doc, _ = ingest_document(
        filename="withdrawn.md", content="Synthetic archive.", uploaded_by=agent_user
    )
    m.KnowledgeDocument.objects.filter(pk=doc.pk).update(
        publication="withdrawn", updated_at=old
    )
    configure(
        1,
        "--closed-customer-days",
        "10",
        "--withdrawn-document-days",
        "10",
        "--except-customer",
        str(held.pk),
    )
    args = ("--version", "1", "--as-of", stamp.isoformat())
    plan = json.loads(command("preview-retention", *args))["categories"]
    assert (
        plan["customer"]["batch"]
        == plan["document"]["batch"]
        == plan["customer"]["exceptions"]
        == 1
    )
    command("apply-retention", *args, "--actor", "test-operator")
    assert set(m.Customer.objects.values_list("pk", flat=True)) == {active.pk, held.pk}
    assert not m.KnowledgeDocument.objects.filter(pk=doc.pk).exists()
    assert m.PrivacyRecoveryRecord.objects.count() == 2


def test_running_worker_blocks_execution(operator, message, agent_user):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from django.db import connections

    from ai.errors import LLMConfigurationError
    from support.analysis_jobs import process_next_analysis_job

    configure()
    job = enqueue_analysis(message, requested_by=agent_user)
    plan = new_case(
        operator, "customer-erasure", message.conversation.customer_id
    ).json()
    started, release = Event(), Event()

    def fake_inference(*args, **kwargs):
        started.set()
        assert release.wait(10)
        raise LLMConfigurationError("Synthetic failure")

    def worker():
        try:
            return process_next_analysis_job()
        finally:
            connections.close_all()

    with (
        patch(
            "support.analysis_jobs.infer_message_analysis", side_effect=fake_inference
        ),
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        running = pool.submit(worker)
        try:
            assert started.wait(10)
            assert confirm(operator, plan).status_code == 409
        finally:
            release.set()
        assert running.result(timeout=10)
    assert m.AnalysisJob.objects.get(pk=job.pk).status == "failed"
    assert (
        confirm(
            operator,
            new_case(
                operator, "customer-erasure", message.conversation.customer_id
            ).json(),
        ).status_code
        == 200
    )
