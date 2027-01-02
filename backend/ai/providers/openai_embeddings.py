from collections.abc import Sequence
from contextlib import contextmanager

from openai import OpenAI
from openai.types import CreateEmbeddingResponse, Embedding

from ..configuration import LLMConfig
from ..embeddings import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, EmbeddingError


class OpenAIEmbeddingClient:
    def __init__(self, sdk: OpenAI):
        self._sdk = sdk

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            response = self._sdk.embeddings.create(
                model=EMBEDDING_MODEL,
                input=list(texts),
                dimensions=EMBEDDING_DIMENSIONS,
                encoding_format="float",
            )
        except Exception:
            raise EmbeddingError("Embedding provider is unavailable.") from None
        if (
            not isinstance(response, CreateEmbeddingResponse)
            or response.model != EMBEDDING_MODEL
            or not isinstance(response.data, list)
            or any(
                not isinstance(item, Embedding) or type(item.index) is not int
                for item in response.data
            )
        ):
            raise EmbeddingError("Embedding provider returned an invalid response.")
        data = sorted(response.data, key=lambda item: item.index)
        if [item.index for item in data] != list(range(len(texts))):
            raise EmbeddingError("Embedding response did not match the request.")
        return [item.embedding for item in data]


@contextmanager
def get_embedding_client():
    config = LLMConfig.from_environment(provider="openai")
    try:
        sdk = OpenAI(
            api_key=config.api_key,
            base_url="https://api.openai.com/v1",
            timeout=min(config.timeout_seconds, 10),
            max_retries=0,
        )
    except Exception:
        raise EmbeddingError("Embedding provider could not be initialized.") from None
    with sdk:
        yield OpenAIEmbeddingClient(sdk)
