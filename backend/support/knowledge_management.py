from datetime import timedelta

from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from ai.embeddings import EMBEDDING_VERSION
from config.workspace import workspace_atomic

from .models import KnowledgeDocument, KnowledgePassage


class StaleKnowledgeDocument(Exception):
    pass


def managed_documents():
    return (
        KnowledgeDocument.objects.annotate(
            passage_count=Count("knowledgepassage"),
            semantic_passage_count=Count(
                "knowledgepassage__embedding",
                filter=Q(knowledgepassage__embedding__version=EMBEDDING_VERSION),
            ),
            has_index=Exists(
                KnowledgePassage.objects.filter(document_id=OuterRef("pk")).exclude(
                    vector={}
                )
            ),
        )
        .defer("content", "content_sha256", "uploaded_by")
        .order_by("-created_at", "-id")
    )


@workspace_atomic
def update_document_publication(document_id, *, publication, expected_updated_at):
    document = (
        KnowledgeDocument.objects.select_for_update()
        .only("updated_at")
        .get(pk=document_id)
    )
    if document.updated_at != expected_updated_at:
        raise StaleKnowledgeDocument
    updated_at = max(timezone.now(), document.updated_at + timedelta(microseconds=1))
    KnowledgeDocument.objects.filter(pk=document_id).update(
        publication=publication, updated_at=updated_at
    )
    return managed_documents().get(pk=document_id)
