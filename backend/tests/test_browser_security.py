import re
from runpy import run_module

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse
from rest_framework.test import APIClient

CSRF_URL = reverse("accounts:csrf")
LOGIN_URL = reverse("accounts:login")


def test_csrf_bootstrap_sets_masked_token_and_cookie_without_session():
    response = APIClient(enforce_csrf_checks=True).get(CSRF_URL)

    assert response.status_code == 200
    assert set(response.json()) == {"csrfToken"}
    token = response.json()["csrfToken"]
    cookie = response.cookies["csrftoken"]
    assert len(token) == 64 and len(cookie.value) == 32
    assert cookie["httponly"] and cookie["samesite"] == "Lax"
    assert "sessionid" not in response.cookies
    assert "no-store" in response.headers["Cache-Control"]


def test_explicit_local_origin_is_allowed_on_api_preflight():
    response = APIClient().options(
        LOGIN_URL,
        HTTP_ORIGIN="http://localhost:3000",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,x-csrftoken",
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert response.headers["Access-Control-Allow-Credentials"] == "true"
    assert "x-csrftoken" in response.headers["Access-Control-Allow-Headers"]
    assert set(response.headers["Access-Control-Expose-Headers"].split(", ")) == {
        "location",
        "retry-after",
        "x-request-id",
    }
    assert re.fullmatch(r"[0-9a-f]{32}", response["X-Request-ID"])
    assert "origin" in response.headers["Vary"].lower()


@pytest.mark.parametrize(
    "origin", ["http://127.0.0.1:3000", "https://untrusted.example", "null"]
)
def test_unconfigured_origins_get_no_cors_access_and_cannot_submit_csrf(origin):
    client = APIClient(enforce_csrf_checks=True)
    response = client.get(CSRF_URL, HTTP_ORIGIN=origin)
    assert "Access-Control-Allow-Origin" not in response.headers
    assert "Access-Control-Allow-Credentials" not in response.headers

    rejected = client.post(
        LOGIN_URL,
        {},
        format="json",
        HTTP_ORIGIN=origin,
        HTTP_X_CSRFTOKEN=response.json()["csrfToken"],
    )
    assert rejected.status_code == 403


def test_cors_is_limited_to_api_paths():
    response = APIClient().get("/", HTTP_ORIGIN="http://localhost:3000")
    assert "Access-Control-Allow-Origin" not in response.headers


def test_knowledge_upload_preflight_allows_content_disposition_from_trusted_origin():
    response = APIClient().options(
        reverse("support:knowledge-document-list"),
        HTTP_ORIGIN="http://localhost:3000",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-disposition,content-type,x-csrftoken",
    )
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    assert "content-disposition" in response.headers["Access-Control-Allow-Headers"]


@pytest.fixture
def runtime_environment(monkeypatch):
    for name in (
        "DJANGO_FRONTEND_ORIGINS",
        "DJANGO_ALLOWED_HOSTS",
        "DJANGO_HSTS_SECONDS",
        "DJANGO_HSTS_INCLUDE_SUBDOMAINS",
        "DJANGO_HSTS_PRELOAD",
        "DJANGO_SECURE_SSL_REDIRECT",
        "DJANGO_TRUST_X_FORWARDED_PROTO",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DJANGO_ENV", "production")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "Ab3$xyZ!9Q@p" * 5)
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "support.example.test")
    monkeypatch.setenv("DJANGO_FRONTEND_ORIGINS", "https://app.example.test")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("POSTGRES_DB", "support_example")
    monkeypatch.setenv("POSTGRES_USER", "support_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "test-only-db-password")
    monkeypatch.setenv("DB_HOST", "127.0.0.1")
    monkeypatch.setenv("DB_PORT", "5432")
    return monkeypatch


def test_production_uses_secure_cookies_and_explicit_origin_allowlist(
    runtime_environment,
):
    config = run_module("config.settings")
    assert config["SESSION_COOKIE_SECURE"] and config["CSRF_COOKIE_SECURE"]
    assert (
        config["CORS_ALLOWED_ORIGINS"]
        == config["CSRF_TRUSTED_ORIGINS"]
        == ["https://app.example.test"]
    )
    assert not config["CORS_ALLOW_ALL_ORIGINS"]
    assert config["DEBUG"] is False
    assert config["ALLOWED_HOSTS"] == ["support.example.test"]
    assert config["SECURE_SSL_REDIRECT"] is True
    assert config["SECURE_HSTS_SECONDS"] == 31_536_000
    assert config["SECURE_CONTENT_TYPE_NOSNIFF"] is True
    assert config["X_FRAME_OPTIONS"] == "DENY"
    assert config["STATIC_ROOT"].name == "staticfiles"


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("DJANGO_ALLOWED_HOSTS", "", "DJANGO_ALLOWED_HOSTS"),
        ("DJANGO_ALLOWED_HOSTS", "*", "DJANGO_ALLOWED_HOSTS"),
        ("DJANGO_ALLOWED_HOSTS", "https://api.example.test", "DJANGO_ALLOWED_HOSTS"),
        ("DJANGO_ALLOWED_HOSTS", "api.example.test:443", "DJANGO_ALLOWED_HOSTS"),
        ("DJANGO_FRONTEND_ORIGINS", "", "DJANGO_FRONTEND_ORIGINS"),
        (
            "DJANGO_FRONTEND_ORIGINS",
            "http://app.example.test",
            "DJANGO_FRONTEND_ORIGINS",
        ),
    ],
)
def test_production_requires_explicit_safe_hosts_and_origins(
    runtime_environment, name, value, message
):
    runtime_environment.setenv(name, value)

    with pytest.raises(ImproperlyConfigured, match=message):
        run_module("config.settings")


def test_production_rejects_debug(runtime_environment):
    runtime_environment.setenv("DJANGO_DEBUG", "true")

    with pytest.raises(ImproperlyConfigured, match="DJANGO_DEBUG must be false"):
        run_module("config.settings")


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("OPENAI_API_KEY", ""),
        ("OPENAI_MODEL", ""),
        ("LLM_PROVIDER", "unsupported"),
    ],
)
def test_production_requires_valid_llm_configuration(runtime_environment, name, value):
    runtime_environment.setenv(name, value)

    with pytest.raises(
        ImproperlyConfigured, match="Production LLM provider configuration"
    ) as error:
        run_module("config.settings")

    assert "test-only-placeholder-key" not in str(error.value)


def test_production_rejects_disabling_https_redirect(runtime_environment):
    runtime_environment.setenv("DJANGO_SECURE_SSL_REDIRECT", "false")

    with pytest.raises(ImproperlyConfigured, match="must be true in production"):
        run_module("config.settings")


def test_production_can_trust_only_the_documented_forwarded_https_header(
    runtime_environment,
):
    runtime_environment.setenv("DJANGO_TRUST_X_FORWARDED_PROTO", "true")
    config = run_module("config.settings")

    assert config["SECURE_PROXY_SSL_HEADER"] == ("HTTP_X_FORWARDED_PROTO", "https")


@pytest.mark.parametrize("trust_forwarded_proto", [False, True])
def test_proxy_https_redirect_and_secure_cookie_behavior(
    runtime_environment, settings, trust_forwarded_proto
):
    if trust_forwarded_proto:
        runtime_environment.setenv("DJANGO_TRUST_X_FORWARDED_PROTO", "true")
    config = run_module("config.settings")
    for name in (
        "ALLOWED_HOSTS",
        "CSRF_COOKIE_SECURE",
        "SECURE_HSTS_SECONDS",
        "SECURE_SSL_REDIRECT",
    ):
        setattr(settings, name, config[name])
    settings.SECURE_PROXY_SSL_HEADER = config.get("SECURE_PROXY_SSL_HEADER")
    client = APIClient()
    headers = {"HTTP_HOST": "support.example.test"}

    assert client.get(CSRF_URL, **headers).status_code == 301
    assert client.get(CSRF_URL, HTTP_X_FORWARDED_SSL="on", **headers).status_code == 301
    response = client.get(CSRF_URL, HTTP_X_FORWARDED_PROTO="https", **headers)
    if trust_forwarded_proto:
        assert response.status_code == 200
        assert response.cookies["csrftoken"]["secure"]
        assert response["Strict-Transport-Security"] == "max-age=31536000"
    else:
        assert response.status_code == 301


@pytest.mark.parametrize("value", ["oops", "-1", "31536001"])
def test_invalid_hsts_configuration_fails_closed(runtime_environment, value):
    runtime_environment.setenv("DJANGO_HSTS_SECONDS", value)

    with pytest.raises(ImproperlyConfigured, match="DJANGO_HSTS_SECONDS"):
        run_module("config.settings")


def test_hsts_preload_requires_subdomains_and_one_year(runtime_environment):
    runtime_environment.setenv("DJANGO_HSTS_PRELOAD", "true")

    with pytest.raises(ImproperlyConfigured, match="requires one-year HSTS"):
        run_module("config.settings")


def test_development_bootstraps_only_localhost_origin(runtime_environment):
    runtime_environment.setenv("DJANGO_ENV", "development")
    runtime_environment.delenv("DJANGO_FRONTEND_ORIGINS", raising=False)
    config = run_module("config.settings")
    assert not config["SESSION_COOKIE_SECURE"] and not config["CSRF_COOKIE_SECURE"]
    assert (
        config["CORS_ALLOWED_ORIGINS"]
        == config["CSRF_TRUSTED_ORIGINS"]
        == ["http://localhost:3000"]
    )


def test_configured_https_origins_are_used_for_cors_and_csrf(runtime_environment):
    runtime_environment.setenv(
        "DJANGO_FRONTEND_ORIGINS",
        "https://app.example.test, https://preview.example.test",
    )
    config = run_module("config.settings")
    assert (
        config["CORS_ALLOWED_ORIGINS"]
        == config["CSRF_TRUSTED_ORIGINS"]
        == ["https://app.example.test", "https://preview.example.test"]
    )


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.example.test",
        "http://localhost:3000",
        "null",
        "https://example.test/",
        "https://example.test?",
        "https://name:password@example.test",
        "https://example.test:99999",
    ],
)
def test_invalid_origin_fails_closed(runtime_environment, origin):
    runtime_environment.setenv("DJANGO_FRONTEND_ORIGINS", origin)
    with pytest.raises(ImproperlyConfigured, match="DJANGO_FRONTEND_ORIGINS") as error:
        run_module("config.settings")
    assert "password" not in str(error.value)
