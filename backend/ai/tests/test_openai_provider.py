import json
from email.utils import formatdate
from logging import Handler, getLogger
from uuid import UUID

import httpx
import pytest

from ai.configuration import LLMConfig
from ai.errors import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMConnectionError,
    LLMInvalidRequestError,
    LLMInvalidResponseError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from ai.metering import observe_attempts
from ai.providers.openai import OpenAILLMClient
from ai.schemas import LLMMessage, LLMResponse, LLMUsage
from config.observability import JSONEventFormatter, reset_job_id, set_job_id

MESSAGES = [LLMMessage("user", "  Fictional sample prompt.  ")]


def reply(**fields):
    body = {
        "object": "response",
        "id": "resp_test",
        "model": "example-snapshot",
        "status": "completed",
        "output": [
            {
                "type": "message",
                "id": "msg_test",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {"type": "output_text", "text": "  READY  ", "annotations": []}
                ],
            },
        ],
        "usage": {"input_tokens": 8, "output_tokens": 2, "total_tokens": 10},
    }
    body.update(fields)
    return httpx.Response(200, json=body)


def failure(status, headers=None, code=None):
    return httpx.Response(
        status,
        headers=headers,
        json={"error": {"message": "SECRET debug details", "code": code}},
    )


@pytest.fixture
def sdk_client():
    def build(outcomes, **options):
        queue = iter(outcomes)
        requests = []
        delays = []

        def handler(request):
            requests.append(request)
            outcome = next(queue)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        return (
            OpenAILLMClient(
                LLMConfig(model="configured-model", api_key="unit-test-key", **options),
                http_client=httpx.Client(transport=httpx.MockTransport(handler)),
                sleeper=delays.append,
            ),
            requests,
            delays,
        )

    return build


def test_responses_sdk_sends_roles_timeout_and_explicit_limits(sdk_client, monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere.example.com/v1")
    response = reply()
    response.headers["x-request-id"] = "req_test"
    client, requests, delays = sdk_client(
        [response], timeout_seconds=9.25, max_output_tokens=192
    )
    messages = [
        LLMMessage("system", "Context"),
        LLMMessage("developer", "Instructions"),
        *MESSAGES,
        LLMMessage("assistant", "Previous reply"),
    ]

    result = client.generate(messages, model="override-model", max_output_tokens=40)

    assert len(requests) == 1 and delays == []
    request = requests[0]
    assert (request.method, str(request.url)) == (
        "POST",
        "https://api.openai.com/v1/responses",
    )
    assert set(request.extensions["timeout"].values()) == {9.25}
    assert json.loads(request.content) == {
        "input": [{"role": m.role, "content": m.content} for m in messages],
        "model": "override-model",
        "max_output_tokens": 40,
        "store": False,
    }
    assert result == LLMResponse(
        "  READY  ", "openai", "example-snapshot", LLMUsage(8, 2, 10), "req_test"
    )


def test_meter_observes_retry_and_usage_even_for_unusable_output(sdk_client):
    observed = []

    def begin(provider, model):
        assert (provider, model) == ("openai", "configured-model")
        return lambda p, m, usage: observed.append((p, m, usage))

    client, _, _ = sdk_client([failure(503), reply(status="incomplete")])
    with observe_attempts(begin), pytest.raises(LLMInvalidResponseError):
        client.generate(MESSAGES)
    assert observed == [
        (None, None, None),
        ("openai", "example-snapshot", LLMUsage(8, 2, 10)),
    ]


@pytest.mark.parametrize(
    "usage, expected", [(None, None), ({"output_tokens": 2}, LLMUsage(output_tokens=2))]
)
def test_default_model_and_missing_metadata(sdk_client, usage, expected):
    client, requests, _ = sdk_client([reply(usage=usage, model=None)])
    result = client.generate(MESSAGES)

    payload = json.loads(requests[0].content)
    assert payload["model"] == "configured-model"
    assert payload["max_output_tokens"] == 500
    assert result.usage == expected
    assert result.model is None
    assert result.provider_request_id is None and result.finish_reason is None


@pytest.mark.parametrize(
    "options", [{"temperature": 0.2}, {"max_output_tokens": 65}, {"model": " "}]
)
def test_invalid_or_model_dependent_options_fail_before_transport(sdk_client, options):
    client, requests, delays = sdk_client([], max_output_tokens=64)
    with pytest.raises(LLMInvalidRequestError):
        client.generate(MESSAGES, **options)
    assert requests == delays == []


@pytest.mark.parametrize(
    "response, message",
    [
        (reply(output=[]), "no usable text"),
        (
            reply(
                output=[
                    {
                        "type": "message",
                        "content": [{"type": "refusal", "refusal": "private refusal"}],
                    }
                ]
            ),
            "no usable text",
        ),
        (reply(status="incomplete"), "did not complete"),
        (reply(output=None), "invalid text output"),
        (reply(usage={"input_tokens": -8}), "invalid token usage"),
    ],
)
def test_unusable_response_has_sanitized_error_and_no_retry(
    sdk_client, response, message
):
    client, requests, delays = sdk_client([response])
    with pytest.raises(LLMInvalidResponseError, match=message) as exc:
        client.generate(MESSAGES)
    assert "private refusal" not in str(exc.value)
    assert len(requests) == 1 and delays == []


@pytest.mark.parametrize(
    "status, code, category",
    [
        (401, None, LLMAuthenticationError),
        (403, None, LLMAuthenticationError),
        (400, None, LLMInvalidRequestError),
        (404, None, LLMInvalidRequestError),
        (422, None, LLMInvalidRequestError),
        (429, "insufficient_quota", LLMRateLimitError),
        (409, None, LLMProviderError),
        (501, None, LLMProviderError),
    ],
)
def test_permanent_failures_are_sanitized_and_never_retried(
    sdk_client, status, code, category, caplog
):
    client, requests, delays = sdk_client(
        [failure(status, {"x-should-retry": "true"}, code)]
    )
    with pytest.raises(category) as exc:
        client.generate(MESSAGES)
    assert exc.value.retryable is False
    assert exc.value.__context__ is None
    for secret in ("SECRET", "unit-test-key", MESSAGES[0].content.strip()):
        assert secret not in str(exc.value) and secret not in caplog.text
    assert len(requests) == 1 and delays == []


@pytest.mark.parametrize(
    "remote_failure, category",
    [
        (httpx.ReadTimeout("secret"), LLMTimeoutError),
        (httpx.ConnectError("secret"), LLMConnectionError),
        (failure(503), LLMProviderError),
        (failure(429), LLMRateLimitError),
    ],
)
def test_transient_failure_can_recover_and_exhaustion_preserves_category(
    sdk_client, remote_failure, category
):
    client, requests, delays = sdk_client([remote_failure, reply()], max_retries=1)
    assert client.generate(MESSAGES).text == "  READY  "
    assert len(requests) == 2 and delays == [0.5]

    client, requests, delays = sdk_client([remote_failure] * 4, max_retries=3)
    with pytest.raises(category) as exc:
        client.generate(MESSAGES)
    assert len(requests) == 4 and delays == [0.5, 1, 2]
    assert exc.value.retryable is True


@pytest.mark.parametrize(
    "headers, delay",
    [
        ({"retry-after-ms": "250"}, 0.25),
        ({"retry-after": "8"}, 8),
        ({"retry-after": formatdate(1006, usegmt=True)}, 6),
        ({"retry-after": "0"}, 0),
        ({"retry-after-ms": "nan", "retry-after": "invalid"}, 0.5),
    ],
)
def test_retry_hints_are_validated_and_honored(sdk_client, monkeypatch, headers, delay):
    monkeypatch.setattr("ai.providers.openai.time", lambda: 1000)
    client, requests, delays = sdk_client([failure(429, headers), reply()])
    client.generate(MESSAGES)
    assert len(requests) == 2 and delays == [delay]


def test_retry_and_final_failure_events_are_sanitized(sdk_client, monkeypatch):
    events = []
    monkeypatch.setattr(
        "ai.providers.openai.emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )
    client, requests, delays = sdk_client([failure(503), reply()], max_retries=1)
    assert client.generate(MESSAGES).text == "  READY  "
    assert events[0][0] == "llm.provider.retry"
    assert events[0][1]["attempt"] == 1
    assert events[0][1]["error_code"] == "LLMProviderError"
    assert len(requests) == 2 and delays == [0.5]

    events.clear()
    client, requests, delays = sdk_client([failure(401)])
    with pytest.raises(LLMAuthenticationError):
        client.generate(MESSAGES)
    assert events == [
        (
            "llm.provider.failed",
            {
                "provider": "openai",
                "model": "configured-model",
                "attempt": 1,
                "error_code": "LLMAuthenticationError",
                "retryable": False,
                "level": 40,
            },
        )
    ]
    assert len(requests) == 1 and delays == []


def test_provider_retry_log_inherits_asynchronous_job_correlation(sdk_client):
    class CaptureHandler(Handler):
        def emit(self, record):
            self.formatted = JSONEventFormatter().format(record)

    logger = getLogger("ai.providers.openai")
    handler = CaptureHandler()
    logger.addHandler(handler)
    previous_level = logger.level
    logger.setLevel("WARNING")
    client, requests, _delays = sdk_client([failure(503), reply()], max_retries=1)
    job_id = UUID("d33b74f2-12c2-4e3a-b4a2-46fc6e2e1379")
    token = set_job_id(job_id)
    try:
        client.generate(MESSAGES)
    finally:
        reset_job_id(token)
        logger.removeHandler(handler)
        logger.setLevel(previous_level)

    assert len(requests) == 2
    record = json.loads(handler.formatted)
    assert record["event"] == "llm.provider.retry"
    assert record["job_id"] == str(job_id)


@pytest.mark.parametrize(
    "headers", [{"retry-after": "11"}, {"x-should-retry": "false"}]
)
def test_unsafe_or_forbidden_retry_hint_stops(sdk_client, headers):
    client, requests, delays = sdk_client([failure(429, headers)])
    with pytest.raises(LLMRateLimitError):
        client.generate(MESSAGES)
    assert len(requests) == 1 and delays == []


def test_zero_retries_and_unexpected_sdk_error(sdk_client, monkeypatch):
    client, requests, delays = sdk_client([failure(503)], max_retries=0)
    with pytest.raises(LLMProviderError):
        client.generate(MESSAGES)
    assert len(requests) == 1 and delays == []

    def unexpected(**kwargs):
        raise RuntimeError("SECRET provider-specific state")

    monkeypatch.setattr(client._sdk.responses, "create", unexpected)
    with pytest.raises(LLMProviderError, match="failed unexpectedly") as exc:
        client.generate(MESSAGES)
    assert "SECRET" not in str(exc.value)
    assert exc.value.__context__ is None


def test_sdk_initializer_errors_are_sanitized(monkeypatch):
    def invalid_connection(**kwargs):
        raise RuntimeError("SECRET proxy credentials")

    monkeypatch.setattr("ai.providers.openai.OpenAI", invalid_connection)
    with pytest.raises(LLMConfigurationError, match="Could not initialize") as exc:
        OpenAILLMClient(LLMConfig(model="test", api_key="test-only-key"))
    assert "SECRET" not in str(exc.value)
    assert exc.value.__context__ is None


def test_deepseek_responses_request_and_provenance(sdk_client, monkeypatch):
    monkeypatch.setenv("OPENAI_PROJECT_ID", "unrelated-project")
    monkeypatch.setenv("OPENAI_ORG_ID", "unrelated-org")
    client, requests, delays = sdk_client([reply()], provider="deepseek")
    result = client.generate([LLMMessage("developer", "Return JSON."), *MESSAGES])
    (request,) = requests
    assert str(request.url) == "https://api.deepseek.com/responses"
    assert request.headers["authorization"] == "Bearer unit-test-key"
    assert not request.headers.get("openai-project")
    assert not request.headers.get("openai-organization")
    body = json.loads(request.content)
    assert [message["role"] for message in body["input"]] == ["system", "user"]
    assert body["reasoning"] == {"effort": "none"}
    assert result.provider == "deepseek"
    assert result.text == "  READY  "
    assert result.usage == LLMUsage(8, 2, 10)
    assert delays == []


def test_deepseek_does_not_inherit_openai_custom_headers(sdk_client, monkeypatch):
    monkeypatch.setenv("OPENAI_CUSTOM_HEADERS", "X-Private: fixture")
    with pytest.raises(LLMConfigurationError, match="OPENAI_CUSTOM_HEADERS"):
        sdk_client([], provider="deepseek")
