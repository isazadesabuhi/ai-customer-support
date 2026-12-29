import os
from uuid import UUID

from ai.errors import LLMConfigurationError


def draft_document_allowlist() -> frozenset[UUID]:
    raw = os.getenv("AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS", "")
    if not raw.strip():
        return frozenset()
    try:
        return frozenset(UUID(entry.strip()) for entry in raw.split(","))
    except ValueError:
        raise LLMConfigurationError(
            "Invalid draft knowledge document allowlist."
        ) from None


def draft_semantic_search_enabled() -> bool:
    return os.getenv("AI_DRAFT_SEMANTIC_SEARCH", "").strip().lower() == "true"
