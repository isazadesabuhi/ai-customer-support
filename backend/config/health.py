"""Minimal public process liveness and database readiness checks."""

import logging

from django.db import DatabaseError, connection
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .observability import emit_event

logger = logging.getLogger(__name__)


@api_view(["GET"])
@permission_classes([AllowAny])
def live(_request):
    return Response({"status": "ok"})


@api_view(["GET"])
@permission_classes([AllowAny])
def ready(_request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            result = cursor.fetchone()
    except DatabaseError as exc:
        emit_event(
            logger,
            "health.database.unavailable",
            level=logging.ERROR,
            error_type=type(exc).__name__,
        )
        return Response(
            {"status": "not_ready", "checks": {"database": "unavailable"}},
            status=503,
        )
    if result != (1,):
        emit_event(
            logger,
            "health.database.unexpected_result",
            level=logging.ERROR,
        )
        return Response(
            {"status": "not_ready", "checks": {"database": "unavailable"}},
            status=503,
        )
    return Response({"status": "ready", "checks": {"database": "ok"}})
