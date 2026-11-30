"""Request timing and server-generated correlation IDs for API traffic."""

import logging
from time import perf_counter
from uuid import uuid4

from .observability import emit_event, reset_request_id, set_request_id

logger = logging.getLogger(__name__)
KNOWN_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})


class RequestMonitoringMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = uuid4().hex
        token = set_request_id(request_id)
        started = perf_counter()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            if request.path_info.startswith("/api/"):
                match = getattr(request, "resolver_match", None)
                route = getattr(match, "view_name", None) or "unmatched"
                status_code = response.status_code
                level = (
                    logging.ERROR
                    if status_code >= 500
                    else logging.WARNING
                    if status_code >= 400
                    else logging.INFO
                )
                emit_event(
                    logger,
                    "http.server.request",
                    level=level,
                    route=route,
                    method=request.method
                    if request.method in KNOWN_METHODS
                    else "OTHER",
                    status_code=status_code,
                    duration_ms=max(0, round((perf_counter() - started) * 1000)),
                )
            return response
        finally:
            reset_request_id(token)
