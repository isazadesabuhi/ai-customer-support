from django.contrib.auth import get_user_model
from django.db.models import Q

from accounts.roles import VIEW_KNOWLEDGE_DOCUMENT, support_role
from ai.knowledge_evidence import (
    MAX_EVIDENCE_CHARACTERS,
    MAX_EVIDENCE_PASSAGES,
    EvidencePassage,
    KnowledgeEvidence,
)
from config.knowledge import draft_document_allowlist

from .document_search import MAX_SEARCH_CHARACTERS, rank_document_passages
from .document_vectors_v1 import term_counts
from .models import KnowledgePassage, KnowledgePublication
from .permissions import MANAGER_ROLES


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
    terms = term_counts(content[:MAX_SEARCH_CHARACTERS])
    if not approved or not terms or not _can_use_knowledge(requester_id):
        return ()

    evidence = []
    remaining = MAX_EVIDENCE_CHARACTERS
    for match in rank_document_passages(
        terms, document_ids=approved, limit=MAX_EVIDENCE_PASSAGES
    ):
        text = match["text"][:remaining]
        if text.strip():
            evidence.append(
                EvidencePassage(match["document_id"], match["position"], text)
            )
            remaining -= len(text)
        if not remaining:
            break
    return tuple(evidence)


def draft_evidence_still_eligible(evidence: KnowledgeEvidence, requester_id) -> bool:
    """Revalidate selected passages under row locks in the final save transaction."""
    selected = Q(pk__in=[])
    for passage in evidence:
        selected |= Q(document_id=passage.document_id, position=passage.position)
    current = {
        (document_id, position): text
        for document_id, position, text in KnowledgePassage.objects.select_for_update()
        .filter(selected)
        .exclude(document__publication=KnowledgePublication.WITHDRAWN)
        .order_by("document_id", "position")
        .values_list("document_id", "position", "text")
    }
    approved = draft_document_allowlist()
    return _can_use_knowledge(requester_id) and all(
        passage.document_id in approved
        and current.get((passage.document_id, passage.position), "").startswith(
            passage.text
        )
        for passage in evidence
    )
