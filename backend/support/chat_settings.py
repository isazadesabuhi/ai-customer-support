from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from ai.languages import LANGUAGES
from config.browser import frontend_origins


def normalize_widget_origins(values):
    if len(values) > 20 or any("," in value or len(value) > 254 for value in values):
        raise ValueError("Provide up to 20 explicit origins.")
    try:
        origins = frontend_origins(
            ",".join(values),
            local_development=getattr(settings, "DJANGO_ENV", "") == "development",
        )
    except ImproperlyConfigured:
        raise ValueError(
            "Use exact HTTPS origins or a local development origin."
        ) from None
    result = []
    for origin in origins:
        parts = urlsplit(origin)
        hostname = parts.hostname.encode("idna").decode("ascii")
        if ":" in hostname:
            hostname = f"[{hostname}]"
        port = parts.port
        if port is not None and port != (443 if parts.scheme == "https" else 80):
            hostname = f"{hostname}:{port}"
        result.append(f"{parts.scheme}://{hostname}")
    return list(dict.fromkeys(result))


def supported_chat_languages(widget):
    return widget.supported_languages or list(LANGUAGES)


def widget_access_revision(widget, *, enabled, origins):
    changed = widget.enabled != enabled or set(widget.allowed_origins) != set(origins)
    return widget.access_revision + int(changed)


def chat_language(session, widget):
    return (
        session.language
        if session.language in supported_chat_languages(widget)
        else widget.default_language
    )


def within_office_hours(widget, now=None):
    if not widget.office_days:
        return True
    local = (now or timezone.now()).astimezone(ZoneInfo(widget.office_timezone))
    return (
        local.weekday() in widget.office_days
        and widget.office_start <= local.time() < widget.office_end
    )


def public_chat_settings(widget):
    return {
        "title": widget.title,
        "welcome_text": widget.welcome_text,
        "accent_color": widget.accent_color,
        "default_language": widget.default_language,
        "supported_languages": supported_chat_languages(widget),
        "has_office_hours": bool(widget.office_days),
        "office_open": within_office_hours(widget),
        "handoff_enabled": widget.handoff_enabled,
    }
