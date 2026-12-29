"""Optional worker-local observation of individual provider attempts."""

from contextlib import contextmanager
from contextvars import ContextVar

_observer = ContextVar("llm_attempt_observer", default=None)


@contextmanager
def observe_attempts(begin):
    token = _observer.set(begin)
    try:
        yield
    finally:
        _observer.reset(token)


def begin_attempt(provider, model):
    begin = _observer.get()
    return begin(provider, model) if begin is not None else None


def metered_client(client, config):
    """Adapters with internal retries observe each transport attempt themselves."""
    from .providers.openai import OpenAILLMClient

    if _observer.get() is None or isinstance(client, OpenAILLMClient):
        return client
    return _ObservedClient(client, config)


class _ObservedClient:
    def __init__(self, client, config):
        self.client = client
        self.config = config

    def generate(self, messages, **options):
        finish = begin_attempt(
            self.config.provider, options.get("model") or self.config.model
        )
        try:
            response = self.client.generate(messages, **options)
        except Exception:
            finish(None, None, None)
            raise
        finish(response.provider, response.model, response.usage)
        return response
