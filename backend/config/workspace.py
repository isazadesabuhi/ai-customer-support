"""Request-local database scope for the shared HTTP process."""

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

from django.conf import settings
from django.core.exceptions import DisallowedHost, ImproperlyConfigured
from django.db import DEFAULT_DB_ALIAS, transaction
from django.http import JsonResponse
from django.http.request import split_domain_port
from django.urls import Resolver404, resolve

from .chat_surface import chat_request_enabled

_database_scope = ContextVar("workspace_database", default=None)


def shared_workspace_mode() -> bool:
    return bool(getattr(settings, "SUPPORT_WORKSPACE_HOSTS", {}))


def workspace_database() -> str:
    alias = _database_scope.get()
    if alias is not None:
        return alias
    if shared_workspace_mode():
        raise ImproperlyConfigured("A workspace database scope is required.")
    return DEFAULT_DB_ALIAS


@contextmanager
def workspace_scope(alias):
    token = _database_scope.set(alias)
    try:
        yield
    finally:
        _database_scope.reset(token)


def workspace_atomic(operation=None):
    if operation is None:
        return transaction.atomic(using=workspace_database())

    @wraps(operation)
    def wrapped(*args, **kwargs):
        with workspace_atomic():
            return operation(*args, **kwargs)

    return wrapped


def workspace_on_commit(callback):
    transaction.on_commit(callback, using=workspace_database())


class WorkspaceDatabaseRouter:
    @staticmethod
    def _route(hints):
        alias = workspace_database()
        instance = hints.get("instance")
        if instance is not None and instance._state.db not in (None, alias):
            raise ValueError("The record belongs to a different database scope.")
        return alias

    def db_for_read(self, model, **hints):
        return self._route(hints)

    def db_for_write(self, model, **hints):
        return self._route(hints)

    def allow_relation(self, obj1, obj2, **hints):
        alias = workspace_database()
        return all(obj._state.db in (None, alias) for obj in (obj1, obj2))


class WorkspaceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not shared_workspace_mode():
            return self.get_response(request)
        if not request.META.get("HTTP_HOST"):
            return JsonResponse({"detail": "Workspace unavailable."}, status=404)
        try:
            host = request.get_host().lower()
        except DisallowedHost:
            return JsonResponse({"detail": "Workspace unavailable."}, status=404)
        domain, port = split_domain_port(host)
        alias = settings.SUPPORT_WORKSPACE_HOSTS.get(domain)
        if alias is None:
            return JsonResponse({"detail": "Workspace unavailable."}, status=404)
        origin = request.headers.get("Origin")
        default_port = "443" if request.is_secure() else "80"
        origin_host = domain if port in ("", default_port) else f"{domain}:{port}"
        if (
            origin is not None
            and origin != f"{request.scheme}://{origin_host}"
            and not self._uses_widget_origin_policy(request)
        ):
            return JsonResponse({"detail": "Workspace access denied."}, status=403)

        with workspace_scope(alias):
            return self.get_response(request)

    @staticmethod
    def _uses_widget_origin_policy(request):
        if not chat_request_enabled(request) or not request.path_info.startswith(
            "/api/chat/v1/"
        ):
            return False
        try:
            match = resolve(
                request.path_info, urlconf=getattr(request, "urlconf", None)
            )
        except Resolver404:
            return False
        return getattr(match.func, "uses_widget_origin_policy", False)
