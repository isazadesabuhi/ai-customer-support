from dataclasses import replace
from io import StringIO
from unittest.mock import Mock
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.utils import timezone

from ai.draft_safety import DraftFindingCode, DraftSafetyFinding
from ai.workflow import AIWorkflowError, WorkflowFailure, WorkflowStage
from support.chat_replies import REPLY_LEASE, process_next_chat_reply
from support.document_ingestion import ingest_document
from support.models import ChatReplyJob, Customer, CustomerAccountLink, SupportOrder

from . import postgres_model_tests
from .test_api_message_analysis import fake_workflow as fake_workflow
from .test_chat_api import _url, create_visitor, origin_client
from .test_chat_api import widget as widget

pytestmark = postgres_model_tests


@pytest.fixture
def ready_widget(widget):
    widget.automated_replies = True
    widget.save(update_fields=["automated_replies"])
    return widget


@pytest.fixture
def model(fake_workflow, monkeypatch):
    factory, workflow = fake_workflow
    monkeypatch.setattr("support.chat_replies.get_ai_workflow", factory)
    return workflow


def _doc(name, publication, user):
    document, _ = ingest_document(
        filename=name,
        content=f"{name}: Unused items may be returned within 30 days.",
        uploaded_by=user,
    )
    document.publication = publication
    document.save(update_fields=["publication"])
    return document


def _submit(client, widget, auth, text, client_id=None):
    return client.post(
        _url(widget, "messages"),
        {"text": text, "client_id": str(client_id or uuid4())},
        format="json",
        **auth,
    )


def _transcript(client, widget, auth):
    return client.get(_url(widget, "messages"), **auth).json()["results"]


def test_chat_reply_budget_replay_and_metered_fallback(
    ready_widget, agent_user, monkeypatch
):
    from ai.schemas import LLMResponse, LLMUsage
    from ai.testing import FakeLLMClient
    from support.company_usage import usage_report

    monkeypatch.setenv("OPENAI_API_KEY", "local-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    fake = FakeLLMClient(
        LLMResponse("invalid output", "fake", "test-model", LLMUsage(5, 2, 7))
    )
    monkeypatch.setattr("ai.workflow.service.get_llm_client", lambda config: fake)
    _doc("Returns.md", "chatbot_approved", agent_user)
    client = origin_client()
    _, auth = create_visitor(client, ready_widget)
    event = uuid4()
    for status in (201, 200):
        assert (
            _submit(
                client, ready_widget, auth, "What are the returns terms?", event
            ).status_code
            == status
        )
    assert process_next_chat_reply()
    assert len(fake.calls) == 1
    report = usage_report(timezone.now().date())
    chat = report["operations"]["chat_reply"]
    assert chat["observations"] == chat["admissions"] == 1
    assert chat["total_tokens"]["known"] == 7
    assert report["reserved_output_tokens"] > 0
    call_command("configure_ai_usage", "limit", "0")
    assert (
        _submit(client, ready_widget, auth, "Please explain returns").status_code == 201
    )
    assert process_next_chat_reply()
    assert len(fake.calls) == 1
    assert ChatReplyJob.objects.order_by("-pk").first().outcome == "fallback"


def test_approved_multilingual_evidence_and_replay(
    ready_widget, agent_user, model, monkeypatch
):
    approved = _doc("Returns.md", "chatbot_approved", agent_user)
    _doc("Internal.md", "internal", agent_user)
    _doc("Withdrawn.md", "withdrawn", agent_user)
    passage = approved.knowledgepassage_set.get()
    semantic = Mock(
        return_value=[
            {
                "document_id": approved.pk,
                "position": passage.position,
                "filename": approved.filename,
                "text": passage.text,
                "score": 0.9,
            }
        ]
    )
    monkeypatch.setattr("support.chat_replies.rank_semantic_passages", semantic)
    model.detect_reply_language.return_value = "fr"
    response = model.run.return_value
    model.run.return_value = replace(
        response,
        draft=replace(
            response.draft,
            draft_text="Vous pouvez retourner les articles inutilisés sous 30 jours.",
        ),
    )
    client = origin_client()
    _, auth = create_visitor(client, ready_widget)
    event_id = uuid4()
    assert (
        _submit(
            client, ready_widget, auth, "Quels sont les délais de retour ?", event_id
        ).status_code
        == 201
    )
    assert (
        _submit(
            client, ready_widget, auth, "Quels sont les délais de retour ?", event_id
        ).status_code
        == 200
    )
    assert ChatReplyJob.objects.count() == 1
    assert process_next_chat_reply()
    assert not process_next_chat_reply()
    passed = model.run.call_args.args[0]
    assert passed.language == "fr"
    assert [item.document_id for item in passed.evidence] == [approved.pk]
    semantic.assert_called_once_with(
        "Quels sont les délais de retour ?",
        document_ids=[approved.pk],
        limit=3,
        chatbot_only=True,
    )
    final = _transcript(client, ready_widget, auth)[-1]
    assert final["content"].startswith("Vous pouvez")
    assert final["sources"] == [f"Returns.md · {passage.position}"]


@pytest.mark.parametrize("failure", ["withdrawn", "safety", "provider", "lease"])
def test_fallback_keeps_restricted_or_failed_answers_private(
    ready_widget,
    agent_user,
    model,
    failure,
):
    document = _doc("Returns.md", "chatbot_approved", agent_user)
    original = model.run.return_value
    if failure == "withdrawn":

        def withdraw(*args, **kwargs):
            document.publication = "withdrawn"
            document.save(update_fields=["publication"])
            return original

        model.run.side_effect = withdraw
    elif failure == "safety":
        findings = (
            DraftSafetyFinding(DraftFindingCode.UNSUPPORTED_CLAIM, "Mocked finding"),
        )
        model.run.return_value = replace(
            original, safety=replace(original.safety, findings=findings)
        )
    elif failure == "provider":
        model.run.side_effect = AIWorkflowError(
            WorkflowStage.DRAFT_GENERATION, WorkflowFailure.TIMEOUT
        )
    client = origin_client()
    _, auth = create_visitor(client, ready_widget)
    assert (
        _submit(
            client, ready_widget, auth, "What are your returns policies?"
        ).status_code
        == 201
    )
    if failure == "lease":
        ChatReplyJob.objects.update(
            status="running", started_at=timezone.now() - REPLY_LEASE
        )
    assert process_next_chat_reply()
    assert not process_next_chat_reply()
    job = ChatReplyJob.objects.get()
    assert job.outcome == "fallback"
    assert "contact support" in _transcript(client, ready_widget, auth)[-1]["content"]
    assert not job.response.public_sources
    if failure == "lease":
        model.run.assert_not_called()


def test_verified_order_replies_are_private_and_revoke_with_link(
    ready_widget,
    customer,
    reviewer,
    model,
):
    own = SupportOrder.objects.create(
        customer=customer,
        reference="OWN-1",
        status="shipped",
        status_as_of=timezone.now(),
    )
    other_customer = Customer.objects.create(name="Other", email="other@example.test")
    SupportOrder.objects.create(
        customer=other_customer,
        reference="OTHER-2",
        status="delivered",
        status_as_of=timezone.now(),
    )
    link = CustomerAccountLink.objects.create(
        customer=customer, user=reviewer, is_active=True
    )
    client = origin_client()
    visitor, auth = create_visitor(client, ready_widget)
    assert (
        _submit(client, ready_widget, auth, f"order {own.reference}").status_code == 201
    )
    assert process_next_chat_reply()
    generic = _transcript(client, ready_widget, auth)[-1]["content"]
    assert "contact support" in generic
    output = StringIO()
    call_command(
        "issue_chat_proof",
        "--session",
        visitor["id"],
        "--verified-link",
        str(link.pk),
        stdout=output,
    )
    assert client.post(
        _url(ready_widget, "verify"),
        {"proof": output.getvalue().strip()},
        format="json",
        **auth,
    ).json()["verified"]
    assert (
        client.patch(
            _url(ready_widget, "session"), {"language": "fr"}, format="json", **auth
        ).status_code
        == 200
    )
    assert _submit(client, ready_widget, auth, "commande OTHER-2").status_code == 201
    assert process_next_chat_reply()
    assert "livrée" not in _transcript(client, ready_widget, auth)[-1]["content"]
    assert (
        _submit(client, ready_widget, auth, f"commande {own.reference}").status_code
        == 201
    )
    assert process_next_chat_reply()
    private = _transcript(client, ready_widget, auth)[-1]
    assert "Commande OWN-1 : expédiée" in private["content"]
    link.is_active = False
    link.save(update_fields=["is_active"])
    assert private["id"] not in [
        row["id"] for row in _transcript(client, ready_widget, auth)
    ]
    model.run.assert_not_called()


def test_reply_admission_limit_keeps_receiving_messages(ready_widget, monkeypatch):
    monkeypatch.setattr("support.chat_sessions.MAX_WIDGET_DAILY_REPLIES", 1)
    client = origin_client()
    _, auth = create_visitor(client, ready_widget)
    assert _submit(client, ready_widget, auth, "Message one").status_code == 201
    assert _submit(client, ready_widget, auth, "Message two").status_code == 201
    assert ChatReplyJob.objects.count() == 1
