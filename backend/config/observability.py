"""Privacy-conscious structured application events and request correlation."""

import json
import logging
import math
import re
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_job_id: ContextVar[str | None] = ContextVar("job_id", default=None)
REQUEST_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
SAFE_FIELDS = frozenset(
    {
        "route",
        "method",
        "status_code",
        "duration_ms",
        "job_id",
        "stage",
        "provider",
        "model",
        "error_type",
        "error_code",
        "retryable",
        "attempt",
        "retry_after_seconds",
        "queue_depth",
        "expired_count",
        "request_count",
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "token_usage_reported",
        "quota_type",
        "outcome",
        "workspace",
    }
)
SAFE_EVENT_PATTERN = re.compile(r"^[a-z0-9_.-]{1,80}$")


def current_request_id() -> str | None:
    return _request_id.get()


def set_request_id(value: str):
    if not isinstance(value, str) or not REQUEST_ID_PATTERN.fullmatch(value):
        raise ValueError("Request IDs must be 32 lowercase hexadecimal characters.")
    return _request_id.set(value)


def reset_request_id(token) -> None:
    _request_id.reset(token)


def current_job_id() -> str | None:
    return _job_id.get()


def set_job_id(value: UUID):
    return _job_id.set(str(value))


def reset_job_id(token) -> None:
    _job_id.reset(token)


def _safe_value(value: Any) -> str | int | float | bool | None:
    if value is None or type(value) in (int, bool):
        return value
    if type(value) is float:
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        clean = "".join(character for character in value if character >= " ")
        return clean[:128]
    return None


def emit_event(
    logger: logging.Logger,
    event: str,
    *,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    """Emit only whitelisted metadata; logging must never interrupt application work."""
    safe_event = event if SAFE_EVENT_PATTERN.fullmatch(event) else "application.event"
    safe_fields = {
        key: _safe_value(value) for key, value in fields.items() if key in SAFE_FIELDS
    }
    try:
        logger.log(
            level,
            safe_event,
            extra={"event": safe_event, "event_fields": safe_fields},
        )
    except Exception:
        # Observability is best-effort and must not break API or worker behavior.
        return


class JSONEventFormatter(logging.Formatter):
    """Serialize a fixed event envelope without formatting arbitrary log messages."""

    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, "event", None)
        if not isinstance(event, str) or not SAFE_EVENT_PATTERN.fullmatch(event):
            event = "framework.log"
        fields = getattr(record, "event_fields", {})
        if not isinstance(fields, dict):
            fields = {}
        safe_fields = {
            key: _safe_value(value)
            for key, value in fields.items()
            if key in SAFE_FIELDS
        }
        request_id = getattr(record, "request_id", None) or current_request_id()
        job_id = safe_fields.get("job_id") or current_job_id()
        envelope = {
            "timestamp": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "severity": record.levelname,
            "logger": record.name[:128],
            "event": event,
            "request_id": request_id
            if isinstance(request_id, str) and REQUEST_ID_PATTERN.fullmatch(request_id)
            else None,
            "job_id": job_id,
            **safe_fields,
        }
        try:
            return json.dumps(envelope, ensure_ascii=True, separators=(",", ":"))
        except (TypeError, ValueError):
            return (
                '{"severity":"ERROR","logger":"config.observability",'
                '"event":"logging.format_failed","request_id":null}'
            )
