from django.contrib.auth import get_user_model
from django.db.models import Q

from accounts.roles import VIEW_KNOWLEDGE_DOCUMENT, support_role
from ai.knowledge_evidence import (
    MAX_EVIDENCE_CHARACTERS,
    MAX_EVIDENCE_PASSAGES,
    EvidencePassage,
    KnowledgeEvidence,
)
from config.knowledge import draft_document_allowlist, draft_semantic_search_enabled

from .document_search import MAX_SEARCH_CHARACTERS, rank_document_passages
from .document_vectors_v1 import term_counts
from .models import KnowledgePassage, KnowledgePublication
from .permissions import MANAGER_ROLES
from .semantic_knowledge import hybrid_rank, rank_semantic_passages


def _can_use_knowledge(requester_id) -> bool:
    if requester_id is None:
        return False
    user = get_user_model().objects.filter(pk=requester_id).first()
    return (
        user is not None
        and support_role(user) in MANAGER_ROLES
        and user.has_perm(VIEW_KNOWLEDGE_DOCUMENT)
    )


def retrieve_draft_evidence(content: str, requester_id) -> KnowledgeEvidence:
    approved = draft_document_allowlist()
    query = content[:MAX_SEARCH_CHARACTERS]
    terms = term_counts(query)
    if not approved or not terms or not _can_use_knowledge(requester_id):
        return ()

    matches = rank_document_passages(
        terms, document_ids=approved, limit=MAX_EVIDENCE_PASSAGES
    )
    semantic_enabled = draft_semantic_search_enabled()
    if semantic_enabled:
        semantic = rank_semantic_passages(
            query, document_ids=approved, limit=MAX_EVIDENCE_PASSAGES
        )
        matches = hybrid_rank(matches, semantic, limit=MAX_EVIDENCE_PASSAGES)

    evidence = []
    remaining = MAX_EVIDENCE_CHARACTERS
    for match in matches:
        text = match["text"][:remaining]
        if text.strip():
            evidence.append(
                EvidencePassage(match["document_id"], match["position"], text)
            )
            remaining -= len(text)
        if not remaining:
            break
    if semantic_enabled and evidence:
        current = _eligible_passage_text(evidence, requester_id, lock=False)
        evidence = [
            passage
            for passage in evidence
            if current.get((passage.document_id, passage.position), "").startswith(
                passage.text
            )
        ]
    return tuple(evidence)


def _eligible_passage_text(evidence, requester_id, *, lock):
    if not _can_use_knowledge(requester_id):
        return {}
    approved = draft_document_allowlist()
    selected = Q(pk__in=[])
    for passage in evidence:
        selected |= Q(document_id=passage.document_id, position=passage.position)
    queryset = (
        KnowledgePassage.objects.filter(selected, document_id__in=approved)
        .exclude(document__publication=KnowledgePublication.WITHDRAWN)
        .order_by("document_id", "position")
    )
    if lock:
        queryset = queryset.select_for_update()
    return {
        (document_id, position): text
        for document_id, position, text in queryset.values_list(
            "document_id", "position", "text"
        )
    }


def draft_evidence_still_eligible(evidence: KnowledgeEvidence, requester_id) -> bool:
    """Revalidate selected passages under row locks in the final save transaction."""
    current = _eligible_passage_text(evidence, requester_id, lock=True)
    return all(
        current.get((passage.document_id, passage.position), "").startswith(
            passage.text
        )
        for passage in evidence
    )
