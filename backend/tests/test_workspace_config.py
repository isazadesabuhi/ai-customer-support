import json
import runpy

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory

from config.workspace import WorkspaceMiddleware, workspace_database, workspace_scope
from config.workspace_config import workspace_configuration


def _entry(name):
    return {
        "hostname": f"{name}.support.test",
        "database": {
            "POSTGRES_DB": f"{name}_db",
            "POSTGRES_USER": f"{name}_role",
            "POSTGRES_PASSWORD": "synthetic-password",
            "DB_HOST": "db.support.test",
        },
    }


def test_workspace_config_creates_separate_tls_databases():
    raw = json.dumps({name: _entry(name) for name in ("alpha", "beta")})
    hosts, databases = workspace_configuration(raw, environment="production")
    assert hosts == {
        "alpha.support.test": "workspace_alpha",
        "beta.support.test": "workspace_beta",
    }
    assert databases["workspace_alpha"]["NAME"] == "alpha_db"
    assert databases["workspace_beta"]["USER"] == "beta_role"
    assert all(db["OPTIONS"]["sslmode"] == "verify-full" for db in databases.values())
    assert workspace_configuration(None, environment="development") == ({}, {})


def test_shared_production_settings_have_no_default_database_or_cross_origin_access(
    monkeypatch,
):
    monkeypatch.setenv("DJANGO_ENV", "production")
    monkeypatch.setenv("DJANGO_DEBUG", "false")
    monkeypatch.setenv(
        "DJANGO_SECRET_KEY", "synthetic-gateway-test-signing-value-only-" * 2
    )
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "*")
    for name in ("DJANGO_FRONTEND_ORIGINS", "OPENAI_API_KEY", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(
        "SUPPORT_WORKSPACE_DATABASES", json.dumps({"alpha": _entry("alpha")})
    )
    config = runpy.run_module("config.settings")

    assert config["DATABASES"]["default"] == {}
    assert config["ALLOWED_HOSTS"] == ["alpha.support.test"]
    assert config["SESSION_COOKIE_SECURE"] is True
    assert config["CORS_ALLOWED_ORIGINS"] == config["CSRF_TRUSTED_ORIGINS"] == []
    assert config["CORS_ALLOW_CREDENTIALS"] is False
    assert config["USE_X_FORWARDED_HOST"] is False

    monkeypatch.setenv("DJANGO_FRONTEND_ORIGINS", "https://other.support.test")
    with pytest.raises(ImproperlyConfigured, match="same-origin"):
        runpy.run_module("config.settings")


@pytest.mark.parametrize(
    "change",
    [
        {"hostname": "*.support.test"},
        {"hostname": "ALPHA.support.test"},
        {"hostname": "alpha.support.test"},
        {"database": _entry("alpha")["database"]},
        {"database": {**_entry("beta")["database"], "POSTGRES_USER": "alpha_role"}},
        {"database": {**_entry("beta")["database"], "DB_SSLMODE": "disable"}},
        {"database": {**_entry("beta")["database"], "POSTGRES_PASSWORD": 42}},
        {"database": {**_entry("beta")["database"], "NEW_FIELD": "unexpected-value"}},
    ],
)
def test_workspace_config_rejects_malformed_or_shared_targets_without_echoing_input(
    change,
):
    entries = {"alpha": _entry("alpha"), "beta": {**_entry("beta"), **change}}
    with pytest.raises(
        ImproperlyConfigured, match="SUPPORT_WORKSPACE_DATABASES"
    ) as error:
        workspace_configuration(json.dumps(entries), environment="production")
    assert "synthetic-password" not in str(error.value)
    assert "unexpected-value" not in str(error.value)


@pytest.mark.parametrize("raw", ["", "[]", "{}", '{"a": {}, "a": {}}', "{broken"])
def test_explicit_invalid_workspace_configuration_cannot_fall_back(raw):
    with pytest.raises(ImproperlyConfigured):
        workspace_configuration(raw, environment="development")


def test_middleware_requires_exact_host_and_resets_scope(settings):
    settings.ALLOWED_HOSTS = ["alpha.support.test", "other.support.test"]
    settings.SUPPORT_WORKSPACE_HOSTS = {"alpha.support.test": "workspace_alpha"}
    rf = RequestFactory()

    def explode(_request):
        assert workspace_database() == "workspace_alpha"
        raise RuntimeError("test response failure")

    middleware = WorkspaceMiddleware(explode)
    assert middleware(rf.get("/", HTTP_HOST="outside.test")).status_code == 404
    assert middleware(rf.get("/", HTTP_HOST="other.support.test")).status_code == 404
    request = rf.get(
        "/", HTTP_HOST="alpha.support.test", HTTP_ORIGIN="https://other.support.test"
    )
    assert middleware(request).status_code == 403
    with workspace_scope("outer"):
        with pytest.raises(RuntimeError, match="test response failure"):
            middleware(
                rf.get(
                    "/",
                    secure=True,
                    HTTP_HOST="alpha.support.test:443",
                    HTTP_ORIGIN="https://alpha.support.test",
                )
            )
        assert workspace_database() == "outer"
    with pytest.raises(ImproperlyConfigured):
        workspace_database()
