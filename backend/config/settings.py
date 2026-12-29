"""Runtime settings loaded by Django entry points."""

import ipaddress
import os
import re

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

from ai.configuration import LLMConfig
from ai.errors import LLMConfigurationError

from .base_settings import *  # noqa: F403
from .base_settings import BASE_DIR
from .browser import frontend_origins
from .database import postgres_database
from .workspace_config import workspace_configuration

debug_value = os.getenv("DJANGO_DEBUG", "false").strip().lower()
if debug_value not in {"true", "false"}:
    raise ImproperlyConfigured("DJANGO_DEBUG must be true or false.")

DEBUG = debug_value == "true"
DJANGO_ENV = os.getenv("DJANGO_ENV")
local_development = DJANGO_ENV == "development"
production = DJANGO_ENV == "production"
SUPPORT_WORKSPACE_HOSTS, workspace_databases = workspace_configuration(
    os.getenv("SUPPORT_WORKSPACE_DATABASES"), environment=DJANGO_ENV
)
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY.strip():
    if not local_development:
        raise ImproperlyConfigured(
            "Set a non-empty DJANGO_SECRET_KEY outside local development."
        )
    SECRET_KEY = get_random_secret_key()
if production and (len(SECRET_KEY.strip()) < 50 or len(set(SECRET_KEY.strip())) < 5):
    raise ImproperlyConfigured(
        "Production DJANGO_SECRET_KEY must contain at least 50 characters and "
        "five distinct characters."
    )

if DEBUG and (production or SUPPORT_WORKSPACE_HOSTS):
    raise ImproperlyConfigured(
        "DJANGO_DEBUG must be false in production or shared workspace mode."
    )
if production and not SUPPORT_WORKSPACE_HOSTS:
    try:
        LLMConfig.from_environment()
    except LLMConfigurationError:
        raise ImproperlyConfigured(
            "Production LLM provider configuration is incomplete or invalid."
        ) from None

default_hosts = "localhost,127.0.0.1,[::1]" if local_development else ""
allowed_hosts = os.getenv("DJANGO_ALLOWED_HOSTS", default_hosts)
ALLOWED_HOSTS = [host.strip() for host in allowed_hosts.split(",") if host.strip()]
if SUPPORT_WORKSPACE_HOSTS:
    ALLOWED_HOSTS = list(SUPPORT_WORKSPACE_HOSTS)
    USE_X_FORWARDED_HOST = False


def _is_explicit_host(host: str) -> bool:
    if not host or "*" in host:
        return False
    ip_value = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    try:
        address = ipaddress.ip_address(ip_value)
        return address.version == 4 or (host.startswith("[") and host.endswith("]"))
    except ValueError:
        pass
    if len(host) > 253:
        return False
    return all(
        len(label) <= 63
        and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?", label)
        for label in host.rstrip(".").split(".")
    )


if production and (
    not ALLOWED_HOSTS or any(not _is_explicit_host(host) for host in ALLOWED_HOSTS)
):
    raise ImproperlyConfigured(
        "Set DJANGO_ALLOWED_HOSTS to explicit production hostnames without wildcards."
    )

SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not local_development
if SUPPORT_WORKSPACE_HOSTS:
    if os.getenv("DJANGO_FRONTEND_ORIGINS", "").strip():
        raise ImproperlyConfigured("Shared workspaces require same-origin access.")
    CORS_ALLOWED_ORIGINS = []
    CORS_ALLOW_CREDENTIALS = False
else:
    CORS_ALLOWED_ORIGINS = frontend_origins(
        os.getenv("DJANGO_FRONTEND_ORIGINS"), local_development=local_development
    )
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS
if production and not SUPPORT_WORKSPACE_HOSTS and not CORS_ALLOWED_ORIGINS:
    raise ImproperlyConfigured(
        "Set DJANGO_FRONTEND_ORIGINS to explicit HTTPS production origins."
    )


def _boolean_setting(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized not in {"true", "false"}:
        raise ImproperlyConfigured(f"{name} must be true or false.")
    return normalized == "true"


def _integer_setting(name: str, default: int, maximum: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    if not value.isdecimal() or int(value) > maximum:
        raise ImproperlyConfigured(f"{name} must be from 0 through {maximum}.")
    return int(value)


CHAT_PILOT_ENABLED = _boolean_setting("CHAT_PILOT_ENABLED", False)
CHAT_PUBLIC_RELEASE_APPROVED = _boolean_setting("CHAT_PUBLIC_RELEASE_APPROVED", False)
try:
    CHAT_TRUSTED_PROXIES = frozenset(
        ipaddress.ip_address(value.strip())
        for value in os.getenv("CHAT_TRUSTED_PROXIES", "").split(",")
        if value.strip()
    )
except ValueError:
    raise ImproperlyConfigured(
        "CHAT_TRUSTED_PROXIES must contain exact IP addresses."
    ) from None
SECURE_SSL_REDIRECT = _boolean_setting(
    "DJANGO_SECURE_SSL_REDIRECT", not local_development
)
if production and not SECURE_SSL_REDIRECT:
    raise ImproperlyConfigured("DJANGO_SECURE_SSL_REDIRECT must be true in production.")

SECURE_HSTS_SECONDS = _integer_setting(
    "DJANGO_HSTS_SECONDS", 31_536_000 if production else 0, 31_536_000
)
if production and SECURE_HSTS_SECONDS == 0:
    raise ImproperlyConfigured("DJANGO_HSTS_SECONDS must be positive in production.")
SECURE_HSTS_INCLUDE_SUBDOMAINS = _boolean_setting(
    "DJANGO_HSTS_INCLUDE_SUBDOMAINS", False
)
SECURE_HSTS_PRELOAD = _boolean_setting("DJANGO_HSTS_PRELOAD", False)
if SECURE_HSTS_PRELOAD and (
    not SECURE_HSTS_INCLUDE_SUBDOMAINS or SECURE_HSTS_SECONDS < 31_536_000
):
    raise ImproperlyConfigured(
        "DJANGO_HSTS_PRELOAD requires one-year HSTS and included subdomains."
    )
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
if _boolean_setting("DJANGO_TRUST_X_FORWARDED_PROTO", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

STATIC_ROOT = BASE_DIR / "staticfiles"

if SUPPORT_WORKSPACE_HOSTS:
    DATABASES = {"default": {}, **workspace_databases}
    DATABASE_ROUTERS = ["config.workspace.WorkspaceDatabaseRouter"]
else:
    DATABASES = {"default": postgres_database()}
