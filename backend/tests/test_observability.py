import json
import logging
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import resolve

from config.base_settings import _log_level
from config.middleware import RequestMonitoringMiddleware
from config.observability import (
    JSONEventFormatter,
    current_request_id,
    emit_event,
)


def test_container_access_log_uses_only_status_and_duration():
    dockerfile = Path(__file__).resolve().parents[1] / "Dockerfile"
    command = next(
        line for line in dockerfile.read_text().splitlines() if line.startswith("CMD ")
    )
    arguments = json.loads(command.removeprefix("CMD "))
    assert "--access-logfile=-" in arguments
    log_format = next(
        arg.split("=", 1)[1]
        for arg in arguments
        if arg.startswith("--access-logformat=")
    )
    assert log_format % {"s": "200", "D": 123} == "status=200 duration_us=123"


def test_json_formatter_emits_only_whitelisted_fields_and_discards_message_text():
    record = logging.LogRecord(
        name="test.logger",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="sensitive prompt and customer message",
        args=(),
        exc_info=None,
    )
    record.event = "api.exception.unhandled"
    record.event_fields = {
        "status_code": 500,
        "prompt": "do not expose this",
        "customer_text": "do not expose this either",
    }

    result = JSONEventFormatter().format(record)
    parsed = json.loads(result)

    assert parsed["event"] == "api.exception.unhandled"
    assert parsed["status_code"] == 500
    assert "prompt" not in parsed
    assert "customer_text" not in parsed
    assert "sensitive" not in result


def test_formatter_uses_request_context_and_preserves_reported_zero_values():
    logger = logging.getLogger("test.observability")
    previous_level = logger.level
    logger.setLevel(logging.INFO)

    class CapturingHandler(logging.Handler):
        def emit(self, record):
            self.record = record

    handler = CapturingHandler()
    logger.addHandler(handler)
    try:
        emit_event(logger, "ai.workflow.stage.completed", output_tokens=0)
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)

    parsed = json.loads(JSONEventFormatter().format(handler.record))
    assert parsed["request_id"] == current_request_id()
    assert parsed["output_tokens"] == 0


def test_event_logging_failure_is_swallowed():
    class BrokenLogger:
        def log(self, *args, **kwargs):
            raise RuntimeError("logger backend failure")

    emit_event(BrokenLogger(), "application.test", password="must_not_escape")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, "INFO"), ("debug", "DEBUG"), (" WARNING ", "WARNING")],
)
def test_log_level_accepts_only_known_values(value, expected):
    assert _log_level(value) == expected


def test_invalid_log_level_fails_with_sanitized_configuration_error():
    with pytest.raises(ImproperlyConfigured, match="APP_LOG_LEVEL must be"):
        _log_level("DEBUG;password=secret")


def test_middleware_ignores_client_request_id_and_returns_generated_id(monkeypatch):
    from config import middleware

    events = []
    monkeypatch.setattr(
        middleware,
        "emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )
    request = RequestFactory().get(
        "/api/health/live/",
        HTTP_X_REQUEST_ID="attacker-controlled-id",
        HTTP_AUTHORIZATION="Bearer do-not-log",
    )
    request.resolver_match = resolve("/api/health/live/")
    observed_context = []

    def response_handler(_request):
        observed_context.append(current_request_id())
        return HttpResponse("ok")

    response = RequestMonitoringMiddleware(response_handler)(request)

    request_id = response["X-Request-ID"]
    assert len(request_id) == 32
    int(request_id, 16)
    assert request_id != "attacker-controlled-id"
    assert observed_context == [request_id]
    assert current_request_id() is None
    assert events[0][0] == "http.server.request"
    assert events[0][1]["route"] == "health-live"
    assert events[0][1]["status_code"] == 200
    assert "attacker-controlled-id" not in repr(events)
    assert "do-not-log" not in repr(events)


def test_unmatched_api_route_logs_fixed_route_label(monkeypatch):
    from config import middleware

    events = []
    monkeypatch.setattr(
        middleware,
        "emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )
    request = RequestFactory().get("/api/private/path/secret-query?token=value")
    response = RequestMonitoringMiddleware(lambda _request: HttpResponse(status=404))(
        request
    )

    assert response.status_code == 404
    assert events[0][1]["route"] == "unmatched"
    assert "private/path" not in repr(events)
    assert "token" not in repr(events)


def test_unusual_http_method_uses_fixed_log_label(monkeypatch):
    from config import middleware

    events = []
    monkeypatch.setattr(
        middleware,
        "emit_event",
        lambda logger, event, **fields: events.append((event, fields)),
    )
    request = RequestFactory().generic("SECRET-METHOD", "/api/health/live/")
    response = RequestMonitoringMiddleware(lambda _request: HttpResponse("ok"))(request)

    assert response.status_code == 200
    assert events[0][1]["method"] == "OTHER"
    assert "SECRET-METHOD" not in repr(events)
