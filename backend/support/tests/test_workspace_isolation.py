import json
from contextlib import nullcontext
from io import StringIO
from unittest.mock import Mock

import pytest
from django.conf import settings
from django.contrib.sessions.middleware import SessionMiddleware
from django.core.cache import caches
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.http import JsonResponse
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_MANAGER_GROUP
from ai.embeddings import EMBEDDING_DIMENSIONS, EmbeddingError
from ai.schemas import LLMResponse
from ai.testing import FakeLLMClient
from ai.workflow import service as workflow_service
from config.workspace import (
    WorkspaceMiddleware,
    workspace_atomic,
    workspace_database,
    workspace_on_commit,
    workspace_scope,
)
from support import analysis_jobs, conversation_summaries, semantic_knowledge
from support.channels import accept_inbound_message
from support.customer_lookup import (
    grant_customer_lookup_session,
    lookup_customer,
    lookup_order,
)
from support.document_ingestion import ingest_document
from support.draft_knowledge import retrieve_draft_evidence
from support.models import (
    AIAnalysisQuota,
    AnalysisJob,
    Conversation,
    ConversationSummary,
    Customer,
    CustomerAccountLink,
    DraftResponse,
    KnowledgeDocument,
    Message,
    SupportOrder,
)

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        settings.SETTINGS_MODULE != "config.postgres_test_settings",
        reason="Workspace isolation tests require two isolated PostgreSQL databases.",
    ),
    pytest.mark.django_db(databases=["default", "workspace_beta"], transaction=True),
]
ALPHA = "alpha.support.test"
BETA = "beta.support.test"
HOSTS = {ALPHA: "default", BETA: "workspace_beta"}


@pytest.fixture
def companies(settings, django_user_model):
    settings.DATABASE_ROUTERS = ["config.workspace.WorkspaceDatabaseRouter"]
    settings.SUPPORT_WORKSPACE_HOSTS = HOSTS
    settings.ALLOWED_HOSTS = [*HOSTS, "unmapped.support.test"]
    settings.CORS_ALLOWED_ORIGINS = []
    settings.CSRF_TRUSTED_ORIGINS = []
    settings.CORS_ALLOW_CREDENTIALS = False

    companies = {}
    for host, alias in HOSTS.items():
        with workspace_scope(alias):
            user = django_user_model.objects.create_user(id=21, username="staff")
            call_command("provision_support_roles", stdout=StringIO())
            user.groups.add(user.groups.model.objects.get(name=SUPPORT_MANAGER_GROUP))
            customer = Customer.objects.create(name=host, email="customer@example.test")
            conversation = Conversation.objects.create(customer=customer, subject=host)
            message = Message.objects.create(
                conversation=conversation, sender="customer", content=f"refund {host}"
            )
            ingest_document(
                filename="policy.md",
                content=f"refund policy for {host}",
                uploaded_by=user,
            )
            client = APIClient(enforce_csrf_checks=True, HTTP_HOST=host)
            client.force_login(user)
        csrf = client.get(reverse("accounts:csrf")).json()["csrfToken"]
        companies[host] = (client, conversation, message, {"HTTP_X_CSRFTOKEN": csrf})
    return companies


def _job_url(conversation, message):
    return reverse("support:message-analysis", args=[conversation.pk, message.pk])


def test_privacy_operations_are_bound_to_origin_session_and_workspace(companies):
    from uuid import uuid4

    from django.contrib.auth.models import Permission, User

    from support.models import PrivacyPolicy

    subject = uuid4()
    for host, alias in HOSTS.items():
        with workspace_scope(alias):
            PrivacyPolicy.objects.create(pk=1, version=1, owner="operator")
            Customer.objects.create(id=subject, name=host, email="subject@example.test")
            User.objects.get(pk=21).user_permissions.add(
                *Permission.objects.filter(
                    codename__in=("export_customer_data", "erase_privacy_data")
                )
            )
    client, _, _, csrf = companies[ALPHA]
    body = {"case_id": str(uuid4()), "identity_verified": True}
    route = reverse("support:privacy-export", args=[subject])
    assert (
        client.post(route, body, format="json", **csrf).json()["data"]["profile"][0][
            "name"
        ]
        == ALPHA
    )
    plan = client.post(
        reverse("support:privacy-customer-erasure", args=[subject]),
        body,
        format="json",
        **csrf,
    ).json()
    url = reverse("support:privacy-operation", args=[plan["operation_id"]])
    assert companies[BETA][0].get(url).status_code == 404
    assert client.post(url, {"confirm": True}, format="json", **csrf).status_code == 200
    with workspace_scope(HOSTS[BETA]):
        assert Customer.objects.get(pk=subject).name == BETA
    assert (
        client.post(route, body, format="json", HTTP_HOST=BETA, **csrf).status_code
        == 403
    )


def test_usage_report_is_bound_to_manager_session_and_database(companies):
    from uuid import UUID

    from support.models import AIUsageAdmission, AIUsageAttempt, AIUsagePolicy

    for host, cap in ((ALPHA, 10), (BETA, 20)):
        with workspace_scope(HOSTS[host]):
            AIUsagePolicy.objects.update_or_create(
                pk=1, defaults={"daily_output_limit": cap}
            )
            admission = AIUsageAdmission.objects.create(
                id=UUID(int=42), operation="summary", admitted_at=timezone.now()
            )
            AIUsageAttempt.objects.create(
                admission=admission, provider="fake", completed=True, output_tokens=cap
            )
    for host, cap in ((ALPHA, 10), (BETA, 20)):
        client = companies[host][0]
        result = client.get(reverse("accounts:ai-usage")).json()
        assert result["total"]["output_tokens"] == {"known": cap, "reported": 1}
        assert result["current_daily_output_limit"] == cap
    assert (
        companies[ALPHA][0]
        .get(reverse("accounts:ai-usage"), HTTP_HOST=BETA)
        .status_code
        == 403
    )


def test_connector_events_are_scoped_to_workspace(companies):
    fields = {
        "channel": "email",
        "account": "support@example.test",
        "thread_id": "shared-thread",
        "external_id": "shared-event",
        "subject": "Refund",
        "content": "Please check.",
    }
    alpha_customer = companies[ALPHA][1].customer_id
    with workspace_scope(HOSTS[BETA]), pytest.raises(Customer.DoesNotExist):
        accept_inbound_message(customer_id=alpha_customer, **fields)
    for host in (ALPHA, BETA):
        client, conversation, _, _ = companies[host]
        with workspace_scope(HOSTS[host]):
            message, created = accept_inbound_message(
                customer_id=conversation.customer_id, **fields
            )
            assert created
        [result] = client.get(
            reverse("support:conversation-list") + "?channel=email"
        ).json()["results"]
        assert result["id"] == str(message.conversation_id)


def test_postmark_mailbox_credentials_and_receipts_are_scoped(companies):
    from django.contrib.auth.hashers import make_password

    from support.models import ChannelMessage, EmailMailbox

    from .test_inbound_email import MAILBOX, TEST_PASSWORD, URL, _basic, _payload

    with workspace_scope(HOSTS[ALPHA]):
        EmailMailbox.objects.create(
            recipient=MAILBOX,
            credential_hash=make_password(TEST_PASSWORD),
            analysis_actor_id=21,
        )
    event = _payload()
    for host, status in ((BETA, 401), (ALPHA, 200)):
        client = APIClient(HTTP_HOST=host, enforce_csrf_checks=True)
        response = client.post(URL, event, format="json", HTTP_AUTHORIZATION=_basic())
        assert response.status_code == status
    with workspace_scope(HOSTS[ALPHA]):
        receipt = ChannelMessage.objects.get(external_id=event["MessageID"])
        assert receipt.automatic_analysis_job.requested_by_id == 21
    with workspace_scope(HOSTS[BETA]):
        assert not ChannelMessage.objects.exists()
        assert not AnalysisJob.objects.exists()


def test_automation_settings_and_audit_are_workspace_scoped(companies):
    from support.models import AutomationAudit

    url = reverse("support:automation-settings")
    alpha, _, _, headers = companies[ALPHA]
    beta, _, _, _ = companies[BETA]
    defaults = alpha.get(url).json()
    change = {**defaults, "analyze_inbound": False}
    assert alpha.patch(url, change, format="json", **headers).status_code == 200
    assert alpha.get(url).json()["analyze_inbound"] is False
    assert beta.get(url).json() == defaults
    assert AutomationAudit.objects.using("default").count() == 1
    assert not AutomationAudit.objects.using("workspace_beta").exists()


def test_chat_visitor_cannot_cross_workspace_hosts(companies, settings):
    from support.models import ChatWidget

    from .test_chat_api import ORIGIN, _url, create_visitor, origin_client

    settings.CHAT_PILOT_ENABLED = True
    with workspace_scope(HOSTS[ALPHA]):
        widget = ChatWidget.objects.create(enabled=True, allowed_origins=[ORIGIN])
    with workspace_scope(HOSTS[BETA]):
        ChatWidget.objects.create(pk=widget.pk, enabled=True, allowed_origins=[ORIGIN])
    _, auth = create_visitor(origin_client(HTTP_HOST=ALPHA), widget)
    uri = _url(widget, "messages")
    assert origin_client(HTTP_HOST=ALPHA).get(uri, **auth).status_code == 200
    assert origin_client(HTTP_HOST=BETA).get(uri, **auth).status_code == 401


def test_chat_manager_settings_are_workspace_scoped(companies):
    alpha, _, _, csrf = companies[ALPHA]
    beta, _, _, _ = companies[BETA]
    uri = reverse("support:chat-settings-list")
    created = alpha.post(uri, {"title": "Alpha"}, format="json", **csrf)
    assert created.status_code == 201
    assert beta.get(uri).json()["results"] == []
    assert (
        beta.get(
            reverse("support:chat-settings-detail", args=[created.json()["id"]])
        ).status_code
        == 404
    )


def test_chat_analytics_reads_only_selected_workspace(companies):
    from django.utils import timezone

    from support.models import ChatSession, ChatWidget

    with workspace_scope(HOSTS[ALPHA]):
        widget = ChatWidget.objects.create()
        ChatSession.objects.create(
            widget=widget,
            origin="https://shop.example.test",
            token_digest="synthetic-aggr-only",
            expires_at=timezone.now(),
        )
    url = reverse("support:chat-analytics")
    assert companies[ALPHA][0].get(url).json()["sessions"] == 1
    assert companies[BETA][0].get(url).json()["sessions"] == 0


def test_email_feedback_proof_cannot_cross_workspaces(companies, django_user_model):
    from support.feedback import issue_feedback
    from support.ticket_workflow import change_ticket

    with workspace_scope(HOSTS[ALPHA]):
        base = companies[ALPHA][1]
        ticket = Conversation.objects.create(
            customer=base.customer,
            subject="Email",
            channel="email",
            channel_account="support@example.test",
            external_thread_id="test-feedback",
        )
        change_ticket(
            ticket.pk,
            actor=django_user_model.objects.get(pk=21),
            action="resolve",
            expected_updated_at=ticket.updated_at,
        )
        proof = issue_feedback(ticket.pk, "email")["proof"]
    url = reverse("support:customer-feedback")
    for host, expected in ((BETA, 404), (ALPHA, 201)):
        response = APIClient(HTTP_HOST=host, enforce_csrf_checks=True).post(
            url,
            {"proof": proof, "rating": 4},
            format="json",
            HTTP_ORIGIN=f"http://{host}",
        )
        assert response.status_code == expected


def test_customer_directory_and_profile_are_scoped(companies):
    alpha, alpha_conversation, _, _ = companies[ALPHA]
    beta, _, _, beta_csrf = companies[BETA]
    assert [
        row["name"]
        for row in alpha.get(reverse("support:customer-list")).json()["results"]
    ] == [ALPHA]
    assert [
        row["name"]
        for row in beta.get(reverse("support:customer-list")).json()["results"]
    ] == [BETA]
    args = [alpha_conversation.customer_id]
    url = reverse("support:customer-detail", args=args)
    assert beta.get(url).status_code == 404
    assert (
        beta.get(reverse("support:customer-conversations", args=args)).status_code
        == 404
    )
    assert beta.patch(url, {}, format="json", **beta_csrf).status_code == 404


def test_knowledge_management_is_workspace_scoped(companies):
    alpha, _, _, _ = companies[ALPHA]
    beta, _, _, beta_csrf = companies[BETA]
    url = reverse("support:knowledge-document-list") + "?management=1"
    [document] = alpha.get(url).json()["results"]
    detail = reverse("support:knowledge-document-detail", args=[document["id"]])
    passages = reverse("support:knowledge-document-passages", args=[document["id"]])
    assert beta.get(detail).status_code == beta.get(passages).status_code == 404
    assert (
        beta.patch(
            detail,
            {
                "publication": "chatbot_approved",
                "expected_updated_at": document["updated_at"],
            },
            format="json",
            **beta_csrf,
        ).status_code
        == 404
    )


def test_embedding_index_and_retrieval_are_workspace_scoped(companies, monkeypatch):
    document_ids = {
        host: KnowledgeDocument.objects.using(alias).get().pk
        for host, alias in HOSTS.items()
    }
    monkeypatch.setenv(
        "AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS", ",".join(map(str, document_ids.values()))
    )
    monkeypatch.setenv("AI_DRAFT_SEMANTIC_SEARCH", "true")
    embedder = Mock()
    embedder.embed.side_effect = lambda texts: [
        [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1) for _ in texts
    ]
    monkeypatch.setattr(
        semantic_knowledge, "get_embedding_client", lambda: nullcontext(embedder)
    )
    with (
        override_settings(SUPPORT_WORKSPACE_HOSTS={}),
        workspace_scope("workspace_beta"),
    ):
        with pytest.raises(EmbeddingError, match="unavailable"):
            semantic_knowledge.index_knowledge_document(document_ids[ALPHA])
        assert semantic_knowledge.index_knowledge_document(document_ids[BETA]) == 1
        [evidence] = retrieve_draft_evidence("Money back", 21)
        assert evidence.document_id == document_ids[BETA]
    assert embedder.embed.call_args_list[0].args[0] == [f"refund policy for {BETA}"]
    for host, expected in ((ALPHA, 0), (BETA, 1)):
        client = companies[host][0]
        detail = reverse("support:knowledge-document-detail", args=[document_ids[host]])
        assert client.get(detail).json()["semantic_passage_count"] == expected


def test_sessions_hosts_nested_reads_and_cross_company_writes(companies):
    alpha, alpha_conversation, alpha_message, alpha_csrf = companies[ALPHA]
    beta, beta_conversation, _, beta_csrf = companies[BETA]
    inbox = reverse("support:conversation-list")
    assert [row["subject"] for row in alpha.get(inbox).json()["results"]] == [ALPHA]
    assert [row["subject"] for row in beta.get(inbox).json()["results"]] == [BETA]
    assert alpha.get(inbox, HTTP_X_FORWARDED_HOST=BETA).json()["count"] == 1
    assert alpha.get(inbox, HTTP_HOST="unmapped.support.test").status_code == 404
    denied = beta.get(inbox, HTTP_ORIGIN=f"https://{ALPHA}")
    assert denied.status_code == 403
    assert "Access-Control-Allow-Origin" not in denied
    assert not alpha.cookies[settings.SESSION_COOKIE_NAME]["domain"]

    replay = APIClient(HTTP_HOST=BETA)
    replay.cookies[settings.SESSION_COOKIE_NAME] = alpha.cookies[
        settings.SESSION_COOKIE_NAME
    ].value
    assert replay.get(inbox).status_code == 403
    url = reverse("support:conversation-messages", args=[alpha_conversation.pk])
    assert beta.get(url).status_code == 404
    assert (
        beta.post(
            url, {"sender": "agent", "content": "foreign"}, format="json", **beta_csrf
        ).status_code
        == 404
    )
    assert (
        beta.post(
            _job_url(alpha_conversation, alpha_message), {}, format="json", **beta_csrf
        ).status_code
        == 404
    )
    own = alpha.post(
        url, {"sender": "agent", "content": "own update"}, format="json", **alpha_csrf
    )
    assert own.status_code == 201
    assert Message.objects.using("default").filter(pk=own.json()["id"]).exists()
    assert (
        not Message.objects.using("workspace_beta")
        .filter(conversation_id=alpha_conversation.pk)
        .exists()
    )
    assert (
        Message.objects.using("workspace_beta")
        .filter(conversation_id=beta_conversation.pk)
        .count()
        == 1
    )
    added = beta.post(
        inbox,
        {
            "subject": "new beta conversation",
            "customer_id": str(beta_conversation.customer_id),
        },
        format="json",
        **beta_csrf,
    )
    assert added.status_code == 201
    assert (
        Conversation.objects.using("workspace_beta")
        .filter(pk=added.json()["id"])
        .exists()
    )
    assert (
        not Conversation.objects.using("default").filter(pk=added.json()["id"]).exists()
    )


def test_knowledge_dashboard_and_database_readiness_are_scoped(companies):
    alpha, _, _, alpha_csrf = companies[ALPHA]
    beta, _, _, beta_csrf = companies[BETA]
    Conversation.objects.using("workspace_beta").update(status="resolved")
    search = reverse("support:knowledge-search")
    for client, host, csrf in ((alpha, ALPHA, alpha_csrf), (beta, BETA, beta_csrf)):
        result = client.post(search, {"query": "refund"}, format="json", **csrf)
        assert result.status_code == 200
        assert [row["text"] for row in result.json()["results"]] == [
            f"refund policy for {host}"
        ]
    assert alpha.get(reverse("support:dashboard")).json()["conversations"]["open"] == 1
    assert beta.get(reverse("support:dashboard")).json()["conversations"]["open"] == 0

    with (
        CaptureQueriesContext(connections["default"]) as alpha_queries,
        CaptureQueriesContext(connections["workspace_beta"]) as beta_queries,
    ):
        assert beta.get("/api/health/live/").status_code == 200
        response = beta.get("/api/health/ready/")
    assert response.status_code == 200
    assert not alpha_queries
    assert [query["sql"] for query in beta_queries] == ["SELECT 1"]


def test_worker_claims_jobs_and_preserves_quotas_in_the_company_database(
    companies, settings, monkeypatch
):
    settings.AI_ANALYSIS_MAX_REQUESTS_PER_DAY = 1
    job_ids = {}
    for host, (client, conversation, message, csrf) in companies.items():
        response = client.post(
            _job_url(conversation, message), {}, format="json", **csrf
        )
        assert response.status_code == 202
        job_ids[host] = response.json()["id"]
        replay = client.post(_job_url(conversation, message), {}, format="json", **csrf)
        assert replay.json()["id"] == job_ids[host]

    response = companies[BETA][0].get(
        reverse(
            "support:analysis-job",
            args=[companies[BETA][1].pk, companies[BETA][2].pk, job_ids[ALPHA]],
        )
    )
    assert response.status_code == 404
    for host, alias in HOSTS.items():
        assert (
            AIAnalysisQuota.objects.using(alias).get(user__isnull=True).request_count
            == 1
        )
        assert AnalysisJob.objects.using(alias).get().pk.hex == job_ids[host].replace(
            "-", ""
        )

    with pytest.raises(CommandError, match="standalone"):
        call_command("run_analysis_worker", once=True)

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "unused-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    approved_documents = [
        str(KnowledgeDocument.objects.using(alias).get().pk) for alias in HOSTS.values()
    ]
    monkeypatch.setenv("AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS", ",".join(approved_documents))
    payloads = [
        {"language": "und"},
        {"category": "shipping", "explanation": "Shipping."},
        {
            "sentiment": "neutral",
            "urgency": "normal",
            "sentiment_explanation": "Factual.",
            "urgency_explanation": "No deadline.",
        },
        {
            "draft_text": "Could you share your order reference?",
            "needs_information": True,
            "information_needed": ["order reference"],
        },
        {"findings": []},
    ]
    models = iter(
        FakeLLMClient(LLMResponse(json.dumps(item), "fake", "test-model"))
        for item in payloads
    )

    def generate(*args, **kwargs):
        assert not connections["workspace_beta"].in_atomic_block
        return next(models).generate(*args, **kwargs)

    fake = Mock(generate=Mock(side_effect=generate))
    monkeypatch.setattr(workflow_service, "get_llm_client", Mock(return_value=fake))
    monkeypatch.setenv("AI_DRAFT_DEFAULT_LANGUAGE", "fr")
    with (
        override_settings(SUPPORT_WORKSPACE_HOSTS={}),
        workspace_scope("workspace_beta"),
    ):
        assert analysis_jobs.process_next_analysis_job()
    assert AnalysisJob.objects.using("workspace_beta").get().status == "succeeded"
    assert AnalysisJob.objects.using("default").get().status == "queued"
    assert DraftResponse.objects.using("workspace_beta").count() == 1
    assert DraftResponse.objects.using("default").count() == 0
    assert fake.generate.call_count == 5
    assert (
        companies[BETA][0]
        .get(reverse("accounts:ai-usage"))
        .json()["operations"]["analysis"]["observations"]
        == 5
    )
    for call in fake.generate.call_args_list[3:]:
        data = json.loads(call.args[0][-1].content)
        assert data["knowledge_passages"] == [f"refund policy for {BETA}"]
        assert data["language"] == "fr"

    alpha_client = Mock(
        generate=Mock(
            side_effect=[
                LLMResponse(json.dumps(item), "fake", "test-model") for item in payloads
            ]
        )
    )
    monkeypatch.setattr(
        workflow_service, "get_llm_client", Mock(return_value=alpha_client)
    )
    monkeypatch.setenv("AI_DRAFT_DEFAULT_LANGUAGE", "en")
    with override_settings(SUPPORT_WORKSPACE_HOSTS={}):
        assert analysis_jobs.process_next_analysis_job()
    for host, language in ((ALPHA, "en"), (BETA, "fr")):
        client, conversation, message, _ = companies[host]
        result = client.get(
            reverse(
                "support:analysis-job",
                args=[conversation.pk, message.pk, job_ids[host]],
            )
        )
        assert result.status_code == 200
        assert result.json()["analysis"]["detected_language"] == "und"
        assert result.json()["draft"]["language"] == language


def test_summary_worker_and_api_preserve_company_scope(companies, monkeypatch):
    responses = {}
    for host, (client, conversation, _, csrf) in companies.items():
        url = reverse("support:conversation-summary", args=[conversation.pk])
        responses[host] = (client, url)
        assert client.post(url, **csrf).status_code == 202
    alpha_client, alpha_url = responses[ALPHA]
    beta_client, beta_url = responses[BETA]
    assert beta_client.get(alpha_url).status_code == 404

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "unused-test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    payload = {
        "customer_issue": "The customer asks about a refund.",
        "reported_facts": [],
        "unresolved_questions": [],
        "recent_actions": [],
    }
    fake = FakeLLMClient(LLMResponse(json.dumps(payload), "fake", "test-model"))
    monkeypatch.setattr(
        conversation_summaries, "get_llm_client", Mock(return_value=fake)
    )
    with (
        override_settings(SUPPORT_WORKSPACE_HOSTS={}),
        workspace_scope("workspace_beta"),
    ):
        call_command("run_analysis_worker", once=True)

    assert json.loads(fake.calls[0].messages[1].content) == [
        {"sender": "customer", "content": f"refund {BETA}"}
    ]
    assert alpha_client.get(alpha_url).json()["status"] == "queued"
    assert beta_client.get(beta_url).json()["status"] == "current"
    assert ConversationSummary.objects.using("default").get().result is None
    assert ConversationSummary.objects.using("workspace_beta").get().result == payload


def test_verified_customer_order_lookup_follows_the_host(
    companies, rf, django_user_model
):
    cookie_name = settings.SESSION_COOKIE_NAME

    def customer_view(request):
        if not grant_customer_lookup_session(request):
            return JsonResponse({"detail": "Unavailable"}, status=403)
        facts = lookup_customer(request)
        order = lookup_order(request, "order-1")
        return JsonResponse({"name": facts.display_name, "status": order.status})

    middleware = WorkspaceMiddleware(SessionMiddleware(customer_view))
    for host, (client, conversation, _, _) in companies.items():
        with workspace_scope(HOSTS[host]):
            user = django_user_model.objects.create_user(id=47, username="buyer")
            CustomerAccountLink.objects.create(
                user=user, customer_id=conversation.customer_id, is_active=True
            )
            status = "shipped" if host == ALPHA else "processing"
            SupportOrder.objects.create(
                customer_id=conversation.customer_id,
                reference="order-1",
                status=status,
                status_as_of=timezone.now(),
            )
            customer_client = APIClient()
            customer_client.force_login(user)
        key = customer_client.cookies[cookie_name].value
        response = middleware(
            rf.get("/", HTTP_HOST=host, HTTP_COOKIE=f"{cookie_name}={key}")
        )
        assert json.loads(response.content) == {"name": host, "status": status}
        other = BETA if host == ALPHA else ALPHA
        replay = middleware(
            rf.get("/", HTTP_HOST=other, HTTP_COOKIE=f"{cookie_name}={key}")
        )
        assert replay.status_code == 403


def test_workspace_transactions_and_commit_callbacks_use_the_same_connection(companies):
    callbacks = []
    with workspace_scope("workspace_beta"):
        with pytest.raises(RuntimeError, match="rollback test"):
            with workspace_atomic():
                Customer.objects.create(
                    name="Rolled back", email="rolled-back@example.test"
                )
                workspace_on_commit(lambda: callbacks.append("unexpected"))
                assert connections["workspace_beta"].in_atomic_block
                assert not connections["default"].in_atomic_block
                raise RuntimeError("rollback test")
        assert not Customer.objects.filter(email="rolled-back@example.test").exists()
        assert callbacks == []

        with workspace_atomic():
            row = Customer.objects.create(
                name="Committed", email="committed@example.test"
            )
            workspace_on_commit(lambda: callbacks.append(workspace_database()))
            assert callbacks == []
        assert callbacks == ["workspace_beta"]
    assert Customer.objects.using("workspace_beta").filter(pk=row.pk).exists()
    assert not Customer.objects.using("default").filter(pk=row.pk).exists()


def test_login_rate_limit_is_separate_for_each_workspace(companies):
    cache = caches["login_attempts"]
    cache.clear()
    url = reverse("accounts:login")
    try:
        alpha, _, _, alpha_csrf = companies[ALPHA]
        beta, _, _, beta_csrf = companies[BETA]
        for _ in range(10):
            assert alpha.post(url, {}, format="json", **alpha_csrf).status_code == 400
        assert alpha.post(url, {}, format="json", **alpha_csrf).status_code == 429
        assert beta.post(url, {}, format="json", **beta_csrf).status_code == 400
    finally:
        cache.clear()
