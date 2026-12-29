from runpy import run_module

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.database import TEST_DATABASE_NAME, postgres_database


@pytest.fixture(autouse=True)
def database_environment(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "support_example")
    monkeypatch.setenv("POSTGRES_USER", "support_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", " example password ")
    for name in (
        "DJANGO_ENV",
        "DB_HOST",
        "DB_PORT",
        "DB_CONN_MAX_AGE",
        "DB_CONNECTION_PROFILE",
        "DB_SSLMODE",
        "DB_SSLROOTCERT",
        "RENDER",
        "PGHOSTADDR",
        "PGSERVICE",
        "PGSSLROOTCERT",
    ):
        monkeypatch.delenv(name, raising=False)


def test_postgres_configuration_parses_environment_and_defaults():
    assert postgres_database() == {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "support_example",
        "USER": "support_user",
        "PASSWORD": " example password ",
        "HOST": "127.0.0.1",
        "PORT": 5432,
        "OPTIONS": {"connect_timeout": 5},
        "CONN_MAX_AGE": 0,
        "CONN_HEALTH_CHECKS": False,
    }


def test_workspace_tls_settings_do_not_inherit_the_standalone_profile(monkeypatch):
    monkeypatch.setenv("DB_CONNECTION_PROFILE", "render-internal")
    monkeypatch.setenv("DB_SSLMODE", "require")
    workspace = {
        "DJANGO_ENV": "production",
        "POSTGRES_DB": "workspace_alpha",
        "POSTGRES_USER": "workspace_user",
        "POSTGRES_PASSWORD": "synthetic",
        "DB_SSLROOTCERT": "/certs/alpha.pem",
    }
    assert postgres_database(workspace)["OPTIONS"] == {
        "connect_timeout": 5,
        "sslmode": "verify-full",
        "sslrootcert": "/certs/alpha.pem",
    }


def test_runtime_uses_postgres_with_a_custom_port(monkeypatch):
    monkeypatch.setenv("DJANGO_ENV", "development")
    monkeypatch.setenv("DJANGO_DEBUG", "false")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", " 55432 ")

    database = run_module("config.settings")["DATABASES"]["default"]

    assert database["ENGINE"] == "django.db.backends.postgresql"
    assert database["NAME"] == "support_example"
    assert database["HOST"] == "localhost"
    assert database["PORT"] == 55432


def test_production_database_uses_verified_tls_and_persistent_connections(monkeypatch):
    monkeypatch.setenv("DJANGO_ENV", "production")

    database = postgres_database()

    assert database["OPTIONS"] == {"connect_timeout": 5, "sslmode": "verify-full"}
    assert database["CONN_MAX_AGE"] == 60
    assert database["CONN_HEALTH_CHECKS"] is True


@pytest.mark.parametrize(
    "sslmode", ["", "disable", "allow", "prefer", "require", "verify-ca"]
)
def test_production_rejects_postgres_tls_modes_without_certificate_verification(
    monkeypatch, sslmode
):
    monkeypatch.setenv("DJANGO_ENV", "production")
    monkeypatch.setenv("DB_SSLMODE", sslmode)

    with pytest.raises(ImproperlyConfigured, match="must be verify-full"):
        postgres_database()


@pytest.fixture
def render_database_environment(monkeypatch):
    monkeypatch.setenv("DJANGO_ENV", "production")
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("DB_CONNECTION_PROFILE", "render-internal")
    monkeypatch.setenv("DB_HOST", "dpg-0123456789abcdefghij-a")
    monkeypatch.setenv("DB_SSLMODE", "require")
    return monkeypatch


def test_render_internal_database_forces_tls(render_database_environment):
    database = postgres_database()

    assert database["HOST"] == "dpg-0123456789abcdefghij-a"
    assert database["PORT"] == 5432
    assert database["OPTIONS"] == {
        "connect_timeout": 5,
        "sslmode": "require",
        "gssencmode": "disable",
    }


@pytest.mark.parametrize(
    "mode", [None, "", "disable", "allow", "prefer", "verify-ca", "verify-full"]
)
def test_render_requires_explicit_require_mode(render_database_environment, mode):
    if mode is None:
        render_database_environment.delenv("DB_SSLMODE")
    else:
        render_database_environment.setenv("DB_SSLMODE", mode)

    with pytest.raises(ImproperlyConfigured, match="requires DB_SSLMODE=require"):
        postgres_database()


@pytest.mark.parametrize(
    "host",
    [
        "postgres.example.test",
        "127.0.0.1",
        "10.0.0.12",
        "localhost",
        "postgres",
        "dpg-fake-a",
        "dpg-0123456789abcdefghij",
        "dpg-0123456789abcdefghij-b",
        "dpg-0123456789abcdefghij-a.",
        "dpg-0123456789abcdefghij-a.attacker.test",
        "dpg-0123456789abcdefghij-a.oregon-postgres.render.com",
        "dpg-0123456789abcdefghij-a,external.example.test",
        "postgresql://test:test@dpg-0123456789abcdefghij-a/support_example",
    ],
)
def test_render_rejects_non_internal_hostname(render_database_environment, host):
    render_database_environment.setenv("DB_HOST", host)

    with pytest.raises(
        ImproperlyConfigured, match="Render Internal Database URL"
    ) as error:
        postgres_database()

    assert host not in str(error.value)


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("DJANGO_ENV", "development", "Render production runtime"),
        ("RENDER", "false", "Render production runtime"),
        ("DB_PORT", "5433", "port 5432"),
        ("PGHOSTADDR", "192.0.2.1", "PGHOSTADDR"),
        ("PGSERVICE", "untrusted-target", "PGSERVICE"),
        ("DB_SSLROOTCERT", "system", "DB_SSLROOTCERT"),
        ("PGSSLROOTCERT", "system", "PGSSLROOTCERT"),
    ],
)
def test_render_rejects_misconfigured_connection(
    render_database_environment, name, value, message
):
    render_database_environment.setenv(name, value)

    with pytest.raises(ImproperlyConfigured, match=message):
        postgres_database()


def test_render_environment_and_hostname_do_not_enable_exception(
    render_database_environment,
):
    render_database_environment.delenv("DB_CONNECTION_PROFILE")

    with pytest.raises(ImproperlyConfigured, match="must be verify-full"):
        postgres_database()


def test_postgres_rejects_unknown_connection_profile(monkeypatch):
    monkeypatch.setenv("DB_CONNECTION_PROFILE", "render")

    with pytest.raises(ImproperlyConfigured, match="DB_CONNECTION_PROFILE"):
        postgres_database()


@pytest.mark.parametrize("age", ["-1", "3601", "not-a-number"])
def test_postgres_rejects_invalid_connection_age(monkeypatch, age):
    monkeypatch.setenv("DB_CONN_MAX_AGE", age)

    with pytest.raises(ImproperlyConfigured, match="DB_CONN_MAX_AGE"):
        postgres_database()


@pytest.mark.parametrize("name", ["POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"])
def test_runtime_rejects_missing_credentials_without_a_fallback(monkeypatch, name):
    monkeypatch.setenv("DJANGO_ENV", "development")
    monkeypatch.setenv("DJANGO_DEBUG", "false")
    monkeypatch.delenv(name)

    with pytest.raises(ImproperlyConfigured, match=name):
        run_module("config.settings")


@pytest.mark.parametrize("password", ["", " \t "])
def test_rejects_blank_password(monkeypatch, password):
    monkeypatch.setenv("POSTGRES_PASSWORD", password)

    with pytest.raises(ImproperlyConfigured, match="POSTGRES_PASSWORD"):
        postgres_database()


@pytest.mark.parametrize("port", ["", "abc", "1_000", "0", "65536"])
def test_rejects_invalid_port(monkeypatch, port):
    monkeypatch.setenv("DB_PORT", port)

    with pytest.raises(ImproperlyConfigured, match="DB_PORT"):
        postgres_database()


def test_rejects_blank_host(monkeypatch):
    monkeypatch.setenv("DB_HOST", " ")

    with pytest.raises(ImproperlyConfigured, match="DB_HOST"):
        postgres_database()


@pytest.mark.parametrize(
    "name", ["postgres", "template0", "template1", TEST_DATABASE_NAME]
)
def test_runtime_rejects_reserved_database_names(monkeypatch, name):
    monkeypatch.setenv("POSTGRES_DB", name)

    with pytest.raises(ImproperlyConfigured, match="reserved system or test database"):
        postgres_database()


def test_postgres_test_settings_select_an_isolated_database():
    database = run_module("config.postgres_test_settings")["DATABASES"]["default"]

    assert database["NAME"] == "postgres"
    assert database["OPTIONS"]["hostaddr"] == "127.0.0.1"
    assert database["TEST"]["NAME"] == TEST_DATABASE_NAME
    assert database["TEST"]["NAME"] != postgres_database()["NAME"]


def test_postgres_test_settings_reject_remote_hosts(monkeypatch):
    monkeypatch.setenv("DB_HOST", "postgres.example.invalid")

    with pytest.raises(ImproperlyConfigured, match="DB_HOST=127.0.0.1"):
        run_module("config.postgres_test_settings")
