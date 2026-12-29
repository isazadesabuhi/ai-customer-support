"""Parse the shared API's server-side workspace map."""

import json
import re

from django.core.exceptions import ImproperlyConfigured

from .database import postgres_database

_DATABASE_FIELDS = {
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "DB_HOST",
    "DB_PORT",
    "DB_CONN_MAX_AGE",
    "DB_SSLMODE",
    "DB_SSLROOTCERT",
}
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_WORKSPACE_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def workspace_configuration(raw: str | None, *, environment: str | None):
    if raw is None:
        return {}, {}

    try:
        entries = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(entries, dict) or not entries:
            raise ValueError

        hosts = {}
        databases = {}
        targets = set()
        roles = set()
        for name, entry in entries.items():
            if (
                not _WORKSPACE_NAME.fullmatch(name)
                or not isinstance(entry, dict)
                or set(entry) != {"hostname", "database"}
            ):
                raise ValueError
            hostname = entry["hostname"]
            options = entry["database"]
            if (
                not isinstance(hostname, str)
                or len(hostname) > 253
                or not all(_HOST_LABEL.fullmatch(part) for part in hostname.split("."))
                or hostname in hosts
                or not isinstance(options, dict)
                or not options.keys() <= _DATABASE_FIELDS
                or not all(isinstance(value, str) for value in options.values())
            ):
                raise ValueError
            database = postgres_database({**options, "DJANGO_ENV": environment})
            server = (database["HOST"].lower().rstrip("."), database["PORT"])
            target = (*server, database["NAME"])
            role = (*server, database["USER"])
            if target in targets or role in roles:
                raise ValueError
            targets.add(target)
            roles.add(role)
            alias = f"workspace_{name}"
            hosts[hostname] = alias
            databases[alias] = database
    except (ValueError, RecursionError, ImproperlyConfigured):
        raise ImproperlyConfigured(
            "SUPPORT_WORKSPACE_DATABASES must map unique hosts to separate "
            "PostgreSQL databases and dedicated roles."
        ) from None

    return hosts, databases
