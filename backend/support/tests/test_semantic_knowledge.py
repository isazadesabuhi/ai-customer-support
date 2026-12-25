from contextlib import nullcontext
from io import StringIO
from unittest.mock import Mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.roles import SUPPORT_MANAGER_GROUP
from ai.embeddings import EMBEDDING_DIMENSIONS, EmbeddingError
from support import semantic_knowledge
from support.document_ingestion import ingest_document
from support.document_search import search_documents
from support.draft_knowledge import retrieve_draft_evidence
from support.models import KnowledgePassage, KnowledgePassageEmbedding

from . import postgres_model_tests

pytestmark = postgres_model_tests
QUERY = "How can I get my money back?"
REFUND = "Reimbursement is available within fourteen days."
DELIVERY = "Deliveries arrive within a week."


def _vector(index=0):
    return [1 if i == index else 0 for i in range(EMBEDDING_DIMENSIONS)]


@pytest.fixture
def corpus(django_user_model, support_groups, monkeypatch):
    manager = django_user_model.objects.create_user(username="semantic-manager")
    manager.groups.add(support_groups[SUPPORT_MANAGER_GROUP])
    documents = [
        ingest_document(filename=filename, content=text, uploaded_by=manager)[0]
        for filename, text in [
            ("refund.md", REFUND),
            ("delivery.md", DELIVERY),
            ("private.md", "Disallowed content."),
        ]
    ]
    monkeypatch.setenv(
        "AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS",
        ",".join(str(document.pk) for document in documents[:2]),
    )
    monkeypatch.setenv("AI_DRAFT_SEMANTIC_SEARCH", "true")
    fake = Mock()
    fake.embed.side_effect = lambda texts: [
        _vector(1 if text == DELIVERY else 0) for text in texts
    ]
    monkeypatch.setattr(
        semantic_knowledge, "get_embedding_client", lambda: nullcontext(fake)
    )
    return manager, documents, fake


def test_hybrid_improves_paraphrase_and_respects_authorization(
    corpus, agent_user, monkeypatch
):
    manager, (refund, delivery, private), fake = corpus
    assert search_documents(QUERY) == []
    assert retrieve_draft_evidence(QUERY, manager.pk) == ()
    fake.embed.assert_not_called()
    assert semantic_knowledge.index_knowledge_document(refund.pk) == 1
    assert semantic_knowledge.index_knowledge_document(delivery.pk) == 1
    with pytest.raises(EmbeddingError, match="outside"):
        semantic_knowledge.index_knowledge_document(private.pk)
    fake.embed.reset_mock()
    assert retrieve_draft_evidence(QUERY, agent_user.pk) == ()
    fake.embed.assert_not_called()
    [hit] = retrieve_draft_evidence(QUERY, manager.pk)
    assert (hit.document_id, hit.position, hit.text) == (refund.pk, 0, REFUND)
    fake.embed.assert_called_once_with([QUERY])

    client = APIClient()
    client.force_login(manager)
    meta = client.get(
        reverse("support:knowledge-document-detail", args=[refund.pk])
    ).json()
    assert meta["semantic_passage_count"] == 1 and "vector" not in repr(meta)
    monkeypatch.setenv("AI_DRAFT_SEMANTIC_SEARCH", "false")
    assert retrieve_draft_evidence(QUERY, manager.pk) == ()


def test_index_requires_opt_in_and_rebuild_failure_preserves_existing_index(corpus):
    _, (document, *_), fake = corpus
    with pytest.raises(CommandError, match="--live"):
        call_command("index_knowledge_embeddings", document=document.pk)
    fake.embed.assert_not_called()
    out = StringIO()
    call_command(
        "index_knowledge_embeddings", document=document.pk, live=True, stdout=out
    )
    assert "indexed: 1" in out.getvalue()
    assert semantic_knowledge.index_knowledge_document(document.pk) == 0
    fake.embed.assert_called_once_with([REFUND])
    before = KnowledgePassageEmbedding.objects.values().get()
    fake.embed.side_effect = lambda _texts: [[1.0]]
    with pytest.raises(EmbeddingError, match="invalid vector"):
        semantic_knowledge.index_knowledge_document(document.pk, rebuild=True)
    assert KnowledgePassageEmbedding.objects.values().get() == before


@pytest.mark.parametrize(
    "state",
    ["provider_failure", "stale", "old_version", "withdrawn", "candidate_limit"],
)
def test_semantic_fallback_and_source_limits(corpus, monkeypatch, state):
    manager, (refund, delivery, _), fake = corpus
    semantic_knowledge.index_knowledge_document(refund.pk)
    semantic_knowledge.index_knowledge_document(delivery.pk)
    fake.embed.reset_mock()
    if state == "provider_failure":
        fake.embed.side_effect = EmbeddingError("provider unavailable")
        query = "reimbursement"
        [evidence] = retrieve_draft_evidence(query, manager.pk)
        assert evidence.document_id == refund.pk
        fake.embed.assert_called_once_with([query])
        return
    if state == "stale":
        KnowledgePassage.objects.filter(document=refund).update(text="Changed text")
    elif state == "old_version":
        KnowledgePassageEmbedding.objects.filter(passage__document=refund).update(
            version="old"
        )
    elif state == "withdrawn":
        type(refund).objects.filter(pk=refund.pk).update(publication="withdrawn")
    else:
        monkeypatch.setattr(semantic_knowledge, "MAX_SEMANTIC_CANDIDATES", 1)
    assert retrieve_draft_evidence(QUERY, manager.pk) == ()
    if state == "candidate_limit":
        fake.embed.assert_not_called()


def test_withdrawal_during_embedding_prevents_index_and_draft_evidence(corpus):
    manager, (refund, delivery, _), fake = corpus

    def withdraw(document):
        type(document).objects.filter(pk=document.pk).update(publication="withdrawn")
        return [_vector()]

    semantic_knowledge.index_knowledge_document(refund.pk)
    fake.embed.side_effect = lambda _texts: withdraw(delivery)
    with pytest.raises(EmbeddingError, match="unavailable"):
        semantic_knowledge.index_knowledge_document(delivery.pk)
    assert not KnowledgePassageEmbedding.objects.filter(
        passage__document=delivery
    ).exists()

    fake.embed.side_effect = lambda _texts: withdraw(refund)
    assert retrieve_draft_evidence("reimbursement", manager.pk) == ()


def test_index_retries_only_unfinished_batches(corpus, monkeypatch):
    manager, _, fake = corpus
    document, _ = ingest_document(
        filename="multi.md", content="Example policy " * 170, uploaded_by=manager
    )
    monkeypatch.setenv("AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS", str(document.pk))
    monkeypatch.setattr(semantic_knowledge, "MAX_EMBEDDING_BATCH", 1)
    fake.embed.side_effect = [[_vector()], EmbeddingError("temporary failure")]
    with pytest.raises(EmbeddingError, match="temporary failure"):
        semantic_knowledge.index_knowledge_document(document.pk)
    [stored] = KnowledgePassageEmbedding.objects.filter(passage__document=document)
    assert stored.passage.position == 0
    fake.embed.reset_mock()
    fake.embed.side_effect = lambda texts: [_vector() for _ in texts]
    pending = KnowledgePassage.objects.filter(document=document).count() - 1
    assert semantic_knowledge.index_knowledge_document(document.pk) == pending
    assert fake.embed.call_count == pending
