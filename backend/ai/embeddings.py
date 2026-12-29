from collections.abc import Sequence
from math import hypot
from typing import Protocol

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 256
EMBEDDING_VERSION = "openai/text-embedding-3-small/256/v1"
MAX_EMBEDDING_BATCH = 16
MAX_EMBEDDING_CHARACTERS = 1000


class EmbeddingError(Exception):
    """A safe embedding provider or validation failure."""


class EmbeddingClient(Protocol):
    def embed(self, texts: Sequence[str]) -> Sequence[Sequence[float]]: ...


def normalize_vector(values: object) -> tuple[float, ...]:
    if (
        not isinstance(values, (list, tuple))
        or len(values) != EMBEDDING_DIMENSIONS
        or any(
            type(value) not in (int, float) or not -1e6 <= value <= 1e6
            for value in values
        )
    ):
        raise EmbeddingError("Embedding response contained an invalid vector.")
    length = hypot(*values)
    if length == 0:
        raise EmbeddingError("Embedding response contained a zero vector.")
    return tuple(value / length for value in values)


def validated_embeddings(
    client: EmbeddingClient, texts: Sequence[str]
) -> list[tuple[float, ...]]:
    if not 1 <= len(texts) <= MAX_EMBEDDING_BATCH or any(
        not isinstance(text, str)
        or not text.strip()
        or len(text) > MAX_EMBEDDING_CHARACTERS
        for text in texts
    ):
        raise EmbeddingError("Embedding input exceeded the supported limits.")
    vectors = client.embed(texts)
    if not isinstance(vectors, (list, tuple)) or len(vectors) != len(texts):
        raise EmbeddingError("Embedding response did not match the request.")
    return [normalize_vector(vector) for vector in vectors]
