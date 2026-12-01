"""Validate PostgreSQL settings supplied through the process environment."""

import os
import re

from django.core.exceptions import ImproperlyConfigured

TEST_DATABASE_NAME = "test_ai_customer_support"
RENDER_INTERNAL_PROFILE = "render-internal"
# Render uses a bare dpg-<service-id>-a label for the direct primary endpoint.
_RENDER_INTERNAL_HOST = re.compile(r"dpg-[a-z0-9]{18,22}-a")


def _render_tls_options(host: str, port: int, production: bool) -> dict:
    if not production or os.getenv("RENDER") != "true":
        raise ImproperlyConfigured(
            "DB_CONNECTION_PROFILE=render-internal requires a Render production runtime."
        )
    if not _RENDER_INTERNAL_HOST.fullmatch(host) or port != 5432:
        raise ImproperlyConfigured(
            "Use the bare primary hostname and port 5432 from the Render Internal Database URL."
        )
    if os.getenv("DB_SSLMODE", "").strip().lower() != "require":
        raise ImproperlyConfigured(
            "The Render internal profile requires DB_SSLMODE=require."
        )
    if any(os.getenv(name) for name in ("PGHOSTADDR", "PGSERVICE")):
        raise ImproperlyConfigured(
            "Unset PGHOSTADDR and PGSERVICE for the Render internal profile."
        )
    if any(os.getenv(name) for name in ("DB_SSLROOTCERT", "PGSSLROOTCERT")):
        raise ImproperlyConfigured(
            "Unset DB_SSLROOTCERT and PGSSLROOTCERT for the Render internal profile."
        )
    # libpq can prefer GSS encryption over TLS, even with sslmode=require.
    return {"sslmode": "require", "gssencmode": "disable"}


def _tls_options(host: str, port: int, production: bool) -> dict:
    profile = os.getenv("DB_CONNECTION_PROFILE", "verified").strip().lower()
    if profile == RENDER_INTERNAL_PROFILE:
        return _render_tls_options(host, port, production)
    if profile != "verified":
        raise ImproperlyConfigured(
            "DB_CONNECTION_PROFILE must be verified or render-internal."
        )

    raw_sslmode = os.getenv("DB_SSLMODE")
    sslmode = raw_sslmode.strip().lower() if raw_sslmode is not None else ""
    if sslmode and sslmode not in {
        "disable",
        "allow",
        "prefer",
        "require",
        "verify-ca",
        "verify-full",
    }:
        raise ImproperlyConfigured("DB_SSLMODE is not a supported PostgreSQL TLS mode.")
    if production:
        if raw_sslmode is not None and sslmode != "verify-full":
            raise ImproperlyConfigured(
                "Production DB_SSLMODE must be verify-full to validate the server "
                "certificate and hostname."
            )
        sslmode = "verify-full"

    options = {"sslmode": sslmode} if sslmode else {}
    sslrootcert = os.getenv("DB_SSLROOTCERT", "").strip()
    if sslrootcert:
        options["sslrootcert"] = sslrootcert
    return options


def postgres_database() -> dict:
    required = ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    values = {name: os.getenv(name, "") for name in required}
    missing = [name for name, value in values.items() if not value.strip()]
    if missing:
        raise ImproperlyConfigured(
            f"Set non-empty PostgreSQL variables: {', '.join(missing)}."
        )

    database_name = values["POSTGRES_DB"].strip()
    if database_name in {"postgres", "template0", "template1", TEST_DATABASE_NAME}:
        raise ImproperlyConfigured(
            "POSTGRES_DB cannot use a reserved system or test database name."
        )

    host = os.getenv("DB_HOST", "127.0.0.1").strip()
    if not host:
        raise ImproperlyConfigured("DB_HOST must be non-empty.")

    port = os.getenv("DB_PORT", "5432").strip()
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ImproperlyConfigured("DB_PORT must be a whole number from 1 to 65535.")

    connection_age = os.getenv(
        "DB_CONN_MAX_AGE", "60" if os.getenv("DJANGO_ENV") == "production" else "0"
    ).strip()
    if not re.fullmatch(r"[0-9]{1,4}", connection_age) or int(connection_age) > 3600:
        raise ImproperlyConfigured("DB_CONN_MAX_AGE must be from 0 through 3600.")

    production = os.getenv("DJANGO_ENV") == "production"
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": database_name,
        "USER": values["POSTGRES_USER"].strip(),
        "PASSWORD": values["POSTGRES_PASSWORD"],
        "HOST": host,
        "PORT": int(port),
        "OPTIONS": {"connect_timeout": 5, **_tls_options(host, int(port), production)},
        "CONN_MAX_AGE": int(connection_age),
        "CONN_HEALTH_CHECKS": int(connection_age) > 0,
    }
