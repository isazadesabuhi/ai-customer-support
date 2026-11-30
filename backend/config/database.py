"""Validate PostgreSQL settings supplied through the process environment."""

import os
import re

from django.core.exceptions import ImproperlyConfigured

TEST_DATABASE_NAME = "test_ai_customer_support"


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

    options = {"connect_timeout": 5}
    production = os.getenv("DJANGO_ENV") == "production"
    raw_sslmode = os.getenv("DB_SSLMODE")
    if production and raw_sslmode is not None and not raw_sslmode.strip():
        raise ImproperlyConfigured("Production DB_SSLMODE must be verify-full.")
    sslmode = (
        raw_sslmode.strip().lower()
        if raw_sslmode is not None
        else "verify-full"
        if production
        else ""
    )
    if sslmode:
        if sslmode not in {
            "disable",
            "allow",
            "prefer",
            "require",
            "verify-ca",
            "verify-full",
        }:
            raise ImproperlyConfigured(
                "DB_SSLMODE is not a supported PostgreSQL TLS mode."
            )
        if production and sslmode != "verify-full":
            raise ImproperlyConfigured(
                "Production DB_SSLMODE must be verify-full to validate the server "
                "certificate and hostname."
            )
        options["sslmode"] = sslmode
    sslrootcert = os.getenv("DB_SSLROOTCERT", "").strip()
    if sslrootcert:
        options["sslrootcert"] = sslrootcert

    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": database_name,
        "USER": values["POSTGRES_USER"].strip(),
        "PASSWORD": values["POSTGRES_PASSWORD"],
        "HOST": host,
        "PORT": int(port),
        "OPTIONS": options,
        "CONN_MAX_AGE": int(connection_age),
        "CONN_HEALTH_CHECKS": int(connection_age) > 0,
    }
