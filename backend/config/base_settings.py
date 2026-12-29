"""Framework configuration shared by Django and automated tests."""

import os
import re
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


def _positive_limit(name: str, default: int, maximum: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    if not re.fullmatch(r"[0-9]+", value):
        raise ImproperlyConfigured(f"{name} must be a positive whole number.")
    parsed = int(value)
    if not 1 <= parsed <= maximum:
        raise ImproperlyConfigured(f"{name} must be from 1 through {maximum}.")
    return parsed


def _log_level(value: str | None) -> str:
    level = (value or "INFO").strip().upper()
    if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ImproperlyConfigured(
            "APP_LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL."
        )
    return level


AI_ANALYSIS_RATE_LIMIT_PER_MINUTE = _positive_limit(
    "AI_ANALYSIS_RATE_LIMIT_PER_MINUTE", 5, 10_000
)
AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY = _positive_limit(
    "AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY", 20, 100_000
)
AI_ANALYSIS_MAX_REQUESTS_PER_DAY = _positive_limit(
    "AI_ANALYSIS_MAX_REQUESTS_PER_DAY", 100, 1_000_000
)
AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY = _positive_limit(
    "AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY", 500_000, 1_000_000_000
)
APP_LOG_LEVEL = _log_level(os.getenv("APP_LOG_LEVEL"))
STRIPE_TEST_SECRET_KEY = os.getenv("STRIPE_TEST_SECRET_KEY", "")
STRIPE_TEST_TEAM_PRICE = os.getenv("STRIPE_TEST_TEAM_PRICE", "")
STRIPE_TEST_WEBHOOK_SECRET = os.getenv("STRIPE_TEST_WEBHOOK_SECRET", "")
STRIPE_WORKSPACE_WEBHOOK_SECRETS = {
    name.removeprefix("STRIPE_TEST_WEBHOOK_SECRET_").lower(): value
    for name, value in os.environ.items()
    if name.startswith("STRIPE_TEST_WEBHOOK_SECRET_")
}
SUPPORT_ONBOARDING_MAIL_HOST = os.getenv("SUPPORT_ONBOARDING_MAIL_HOST", "")
SUPPORT_ONBOARDING_MAIL_USER = os.getenv("SUPPORT_ONBOARDING_MAIL_USER", "")
SUPPORT_ONBOARDING_MAIL_PASSWORD = os.getenv("SUPPORT_ONBOARDING_MAIL_PASSWORD", "")
SUPPORT_ONBOARDING_FROM_EMAIL = os.getenv("SUPPORT_ONBOARDING_FROM_EMAIL", "")

BASE_DIR = Path(__file__).resolve().parent.parent

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "config",
    "ai",
    "accounts.apps.AccountsConfig",
    "support.apps.SupportConfig",
]

MIDDLEWARE = [
    "config.middleware.RequestMonitoringMiddleware",
    "config.workspace.WorkspaceMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication"
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 60 * 60
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_FAILURE_VIEW = "accounts.views.csrf_failure"

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_ALL_ORIGINS = False
CORS_URLS_REGEX = r"^/api/(?!chat/)"
CHAT_PILOT_ENABLED = False
CHAT_PUBLIC_RELEASE_APPROVED = False
CHAT_TRUSTED_PROXIES = frozenset()
CORS_ALLOW_METHODS = ("GET", "HEAD", "POST", "PATCH", "OPTIONS")
CORS_ALLOW_HEADERS = ("content-type", "content-disposition", "x-csrftoken")
CORS_EXPOSE_HEADERS = ("location", "retry-after", "x-request-id")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json_event": {"()": "config.observability.JSONEventFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json_event",
        }
    },
    "root": {"handlers": ["console"], "level": APP_LOG_LEVEL},
    "loggers": {
        name: {
            "handlers": ["console"],
            "level": APP_LOG_LEVEL,
            "propagate": False,
        }
        for name in (
            "django",
            "django.request",
            "django.server",
            "config",
            "ai",
            "support",
            "accounts",
        )
    },
}

CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "login_attempts": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "login-attempts",
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    },
}

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
