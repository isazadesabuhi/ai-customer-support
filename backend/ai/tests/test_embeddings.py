import json

import httpx
import pytest
from openai import OpenAI

from ai.embeddings import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EmbeddingError,
    normalize_vector,
    validated_embeddings,
)
from ai.providers.openai_embeddings import OpenAIEmbeddingClient


def _vector(index):
    return [1 if i == index else 0 for i in range(EMBEDDING_DIMENSIONS)]


def test_adapter_uses_explicit_dimensions_and_preserves_input_order():
    def respond(request):
        assert request.url.path == "/v1/embeddings"
        assert json.loads(request.content) == {
            "model": EMBEDDING_MODEL,
            "dimensions": EMBEDDING_DIMENSIONS,
            "encoding_format": "float",
            "input": ["first passage", "second passage"],
        }
        return httpx.Response(
            200,
            json={
                "model": EMBEDDING_MODEL,
                "object": "list",
                "usage": {"prompt_tokens": 4, "total_tokens": 4},
                "data": [
                    {"object": "embedding", "index": 1, "embedding": _vector(1)},
                    {"object": "embedding", "index": 0, "embedding": _vector(0)},
                ],
            },
        )

    with OpenAI(
        api_key="unused-test-key",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
    ) as sdk:
        vectors = validated_embeddings(
            OpenAIEmbeddingClient(sdk), ["first passage", "second passage"]
        )
    assert vectors == [tuple(_vector(0)), tuple(_vector(1))]


@pytest.mark.parametrize(
    "first_value", [True, float("nan"), float("inf"), 10**500, "1"]
)
def test_invalid_vector_values_fail_safely(first_value):
    vector = _vector(0)
    vector[0] = first_value
    with pytest.raises(EmbeddingError, match="invalid vector"):
        normalize_vector(vector)


def test_adapter_handles_status_failure_without_provider_text():
    def respond(_request):
        return httpx.Response(
            429, json={"error": {"message": "private provider detail"}}
        )

    with OpenAI(
        api_key="unused-test-key",
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
    ) as sdk:
        with pytest.raises(
            EmbeddingError, match="^Embedding provider is unavailable[.]$"
        ):
            validated_embeddings(OpenAIEmbeddingClient(sdk), ["rift"])
