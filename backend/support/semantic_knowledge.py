from hashlib import sha256
from itertools import batched

from ai.embeddings import (
    EMBEDDING_VERSION,
    MAX_EMBEDDING_BATCH,
    EmbeddingError,
    normalize_vector,
    validated_embeddings,
)
from ai.errors import LLMConfigurationError
from ai.providers.openai_embeddings import get_embedding_client
from config.knowledge import draft_document_allowlist
from config.workspace import workspace_atomic

from .models import (
    KnowledgeDocument,
    KnowledgePassage,
    KnowledgePassageEmbedding,
    KnowledgePublication,
)

MAX_SEMANTIC_CANDIDATES = 512
MIN_SEMANTIC_SIMILARITY = 0.4


def _digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def _active_passages(document_ids):
    return KnowledgePassage.objects.filter(document_id__in=document_ids).exclude(
        document__publication=KnowledgePublication.WITHDRAWN
    )


def _eligible_document(document_id, queryset):
    if document_id not in draft_document_allowlist():
        raise EmbeddingError("The document is outside the workspace draft allowlist.")
    if (
        not queryset.filter(pk=document_id)
        .exclude(publication=KnowledgePublication.WITHDRAWN)
        .first()
    ):
        raise EmbeddingError("The document is unavailable for semantic indexing.")


def _verify_source_text(document_id, batch):
    sample = dict(batch)
    current = dict(
        _active_passages([document_id]).filter(pk__in=sample).values_list("pk", "text")
    )
    if current != sample:
        raise EmbeddingError("The document changed. Retry indexing.")


@workspace_atomic
def _store_batch(document_id, batch, vectors):
    _eligible_document(
        document_id, KnowledgeDocument.objects.select_for_update().only("id")
    )
    _verify_source_text(document_id, batch)
    KnowledgePassageEmbedding.objects.bulk_create(
        [
            KnowledgePassageEmbedding(
                passage_id=passage_id,
                version=EMBEDDING_VERSION,
                text_sha256=_digest(text),
                vector=vector,
            )
            for (passage_id, text), vector in zip(batch, vectors, strict=True)
        ],
        update_conflicts=True,
        unique_fields=["passage"],
        update_fields=["version", "text_sha256", "vector"],
    )


def index_knowledge_document(document_id, *, rebuild=False):
    _eligible_document(document_id, KnowledgeDocument.objects.only("id"))
    passages = list(
        _active_passages([document_id])
        .exclude(vector={})
        .order_by("position")
        .values_list("pk", "text", "embedding__version", "embedding__text_sha256")[
            : MAX_SEMANTIC_CANDIDATES + 1
        ]
    )
    if len(passages) > MAX_SEMANTIC_CANDIDATES:
        raise EmbeddingError("This document exceeds the semantic passage limit.")
    pending = [
        (pk, text)
        for pk, text, version, digest in passages
        if rebuild or version != EMBEDDING_VERSION or digest != _digest(text)
    ]
    if not pending:
        return 0
    with get_embedding_client() as client:
        for batch in batched(pending, MAX_EMBEDDING_BATCH):
            _eligible_document(document_id, KnowledgeDocument.objects.only("id"))
            _verify_source_text(document_id, batch)
            vectors = validated_embeddings(client, [text for _, text in batch])
            _store_batch(document_id, batch, vectors)
    return len(pending)


def rank_semantic_passages(query, *, document_ids, limit, chatbot_only=False):
    passages = _active_passages(document_ids)
    if chatbot_only:
        passages = passages.filter(
            document__publication=KnowledgePublication.CHATBOT_APPROVED
        )
    candidates = list(
        passages.filter(embedding__version=EMBEDDING_VERSION)
        .order_by("document_id", "position")
        .values_list(
            "document_id",
            "position",
            "document__filename",
            "text",
            "embedding__text_sha256",
            "embedding__vector",
        )[: MAX_SEMANTIC_CANDIDATES + 1]
    )
    if not candidates or len(candidates) > MAX_SEMANTIC_CANDIDATES:
        return []
    usable = []
    for document_id, position, filename, text, digest, vector in candidates:
        if digest != _digest(text):
            continue
        try:
            normalized = normalize_vector(vector)
        except EmbeddingError:
            continue
        usable.append((document_id, position, filename, text, normalized))
    if not usable:
        return []
    try:
        with get_embedding_client() as client:
            [question] = validated_embeddings(client, [query])
    except (EmbeddingError, LLMConfigurationError):
        return []

    matches = []
    for document_id, position, filename, text, vector in usable:
        score = sum(left * right for left, right in zip(question, vector, strict=True))
        if score >= MIN_SEMANTIC_SIMILARITY:
            matches.append(
                {
                    "document_id": document_id,
                    "position": position,
                    "filename": filename,
                    "text": text,
                    "score": min(score, 1.0),
                }
            )
    return sorted(
        matches,
        key=lambda match: (-match["score"], match["document_id"], match["position"]),
    )[:limit]


def hybrid_rank(lexical, semantic, *, limit):
    if not semantic:
        return lexical
    combined = {}
    for weight, matches in ((0.4, lexical), (0.6, semantic)):
        for match in matches:
            key = (match["document_id"], match["position"])
            previous = combined.get(key)
            score = weight * match["score"] + (previous["score"] if previous else 0)
            combined[key] = {**match, "score": score}
    return sorted(
        combined.values(),
        key=lambda match: (-match["score"], match["document_id"], match["position"]),
    )[:limit]
