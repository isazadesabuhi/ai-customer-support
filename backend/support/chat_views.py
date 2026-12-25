import json

from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt

from config.chat_surface import chat_request_enabled
from config.workspace import workspace_atomic

from .chat_handoff import request_human, visitor_handoff
from .chat_limits import admit_session_request, admit_visitor_request
from .chat_sessions import (
    ChatError,
    accept_chat_message,
    create_chat_session,
    current_session,
    parse_public_uuid,
    public_chat_events,
    redeem_chat_proof,
    verified_chat_customer,
)
from .chat_settings import chat_language, public_chat_settings, supported_chat_languages
from .feedback import feedback_state, issue_feedback, submit_feedback
from .models import ChatWidget, CommunicationChannel

MAX_CHAT_PAYLOAD = 16 * 1024
MESSAGE_PAGE_SIZE = 25
CHAT_METHODS = {
    "config": ("GET",),
    "sessions": ("POST",),
    "session": ("GET", "PATCH", "DELETE"),
    "messages": ("GET", "POST"),
    "verify": ("POST",),
    "handoff": ("POST",),
    "feedback-token": ("POST",),
    "feedback": ("POST",),
}


def read_chat_fields(request, names, *, optional=()):
    if request.content_type != "application/json":
        raise ChatError(415, "json_required")
    if request.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ChatError(415, "unsupported_encoding")
    length = request.headers.get("Content-Length")
    if length is not None:
        if not length.isascii() or not length.isdecimal():
            raise ChatError(400, "invalid_request")
        if len(length) > 5 or int(length) > MAX_CHAT_PAYLOAD:
            raise ChatError(413, "request_too_large")
    raw = request.read(MAX_CHAT_PAYLOAD + 1)
    if len(raw) > MAX_CHAT_PAYLOAD:
        raise ChatError(413, "request_too_large")
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        raise ChatError(400, "invalid_request") from None
    if not isinstance(body, dict) or not names <= body.keys() <= names.union(optional):
        raise ChatError(400, "invalid_request")
    return body


def _session_data(session, widget):
    return {
        "id": str(session.pk),
        "expires_at": session.expires_at.isoformat(),
        "verified": verified_chat_customer(session) is not None,
        "language": chat_language(session, widget),
    }


def chat_message_data(event):
    return {
        "id": str(event.message_id),
        "sender": event.message.sender,
        "content": event.message.content,
        "created_at": event.message.created_at.isoformat(),
        **({"private": True} if event.audience_customer_id else {}),
        **({"sources": event.public_sources} if event.public_sources else {}),
    }


def _history(request, session):
    after = request.GET.getlist("after")
    if after and (
        len(after) != 1
        or len(after[0]) > 19
        or not after[0].isascii()
        or not after[0].isdecimal()
    ):
        raise ChatError(400, "invalid_cursor")
    cursor = int(after[0]) if after else 0
    if cursor > 2**63 - 1:
        raise ChatError(400, "invalid_cursor")
    customer_id = verified_chat_customer(session)
    events = list(
        public_chat_events(session, customer_id)
        .filter(pk__gt=cursor)
        .order_by("pk")[: MESSAGE_PAGE_SIZE + 1]
    )
    results = events[:MESSAGE_PAGE_SIZE]
    handoff = visitor_handoff(session, session.widget)
    return JsonResponse(
        {
            "results": [chat_message_data(event) for event in results],
            "cursor": str(results[-1].pk if results else cursor),
            "has_more": len(events) > MESSAGE_PAGE_SIZE,
            "verified": customer_id is not None,
            "handoff": handoff,
            **(
                {"feedback": feedback_state(session.conversation)}
                if handoff["state"] == "closed"
                else {}
            ),
        }
    )


def _dispatch(request, action, widget, origin):
    if action == "config":
        return JsonResponse(public_chat_settings(widget))
    if action == "sessions":
        read_chat_fields(request, set())
        session, token = create_chat_session(widget, origin)
        return JsonResponse(
            {**_session_data(session, widget), "token": token}, status=201
        )
    authorization = request.headers.get("Authorization", "")
    session = current_session(widget, origin, authorization)
    if delay := admit_session_request(session.pk, action):
        raise ChatError(429, "rate_limit", retry_after=delay)
    if request.method == "GET":
        return (
            _history(request, session)
            if action == "messages"
            else JsonResponse(_session_data(session, widget))
        )
    with workspace_atomic():
        session = current_session(widget, origin, authorization, lock=True)
        widget = ChatWidget.objects.select_for_update().get(pk=widget.pk)
        if (
            not widget.enabled
            or origin not in widget.allowed_origins
            or session.access_revision != widget.access_revision
        ):
            raise ChatError(401, "invalid_session")
        session.widget = widget
        if action == "session":
            if request.method == "PATCH":
                language = read_chat_fields(request, {"language"})["language"]
                if language not in supported_chat_languages(widget):
                    raise ChatError(400, "invalid_language")
                session.language = language
                session.save(update_fields=["language"])
                return JsonResponse(_session_data(session, widget))
            session.revoked_at = timezone.now()
            session.save(update_fields=["revoked_at"])
            return HttpResponse(status=204)
        if action == "verify":
            proof = read_chat_fields(request, {"proof"})["proof"]
            redeem_chat_proof(session, proof)
            return JsonResponse(_session_data(session, widget))
        if action == "handoff":
            read_chat_fields(request, set())
            return JsonResponse(request_human(session, widget))
        if action == "feedback-token":
            read_chat_fields(request, set())
            return JsonResponse(
                issue_feedback(session.conversation_id, CommunicationChannel.CHAT)
            )
        if action == "feedback":
            body = read_chat_fields(request, {"proof", "rating"}, optional=("comment",))
            created = submit_feedback(
                body["proof"],
                body["rating"],
                body.get("comment", ""),
                channel=CommunicationChannel.CHAT,
                conversation_id=session.conversation_id,
            )
            return JsonResponse({"submitted": True}, status=201 if created else 200)
        body = read_chat_fields(request, {"client_id", "text"})
        event, created = accept_chat_message(
            session, parse_public_uuid(body["client_id"]), body["text"]
        )
        return JsonResponse(chat_message_data(event), status=201 if created else 200)


@csrf_exempt
@never_cache
def chat_api(request, widget_id, action):
    origin = request.headers.get("Origin", "")
    if (
        not origin
        and request.method == "GET"
        and request.headers.get("Sec-Fetch-Site") == "same-origin"
    ):
        origin = request.build_absolute_uri("/").removesuffix("/")
    widget = (
        ChatWidget.objects.filter(pk=widget_id, enabled=True).first()
        if chat_request_enabled(request) and 0 < len(origin) <= 254
        else None
    )
    if widget is None or origin == "null" or origin not in widget.allowed_origins:
        response = JsonResponse({"code": "widget_unavailable"}, status=404)
        return _chat_headers(response)
    methods = CHAT_METHODS[action]
    if delay := admit_visitor_request(request):
        response = JsonResponse(
            {"code": "rate_limit"}, status=429, headers={"Retry-After": str(delay)}
        )
    elif request.method == "OPTIONS":
        headers = {
            name.strip().lower()
            for name in request.headers.get("Access-Control-Request-Headers", "").split(
                ","
            )
            if name.strip()
        }
        permitted = request.headers.get(
            "Access-Control-Request-Method"
        ) in methods and headers <= {"authorization", "content-type"}
        response = HttpResponse(status=204 if permitted else 403)
        if permitted:
            response["Access-Control-Allow-Methods"] = ", ".join(methods)
            response["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    elif request.method not in methods:
        response = JsonResponse({"code": "method_not_allowed"}, status=405)
        response["Allow"] = ", ".join((*methods, "OPTIONS"))
    else:
        try:
            response = _dispatch(request, action, widget, origin)
        except ChatError as error:
            response = JsonResponse({"code": error.code}, status=error.status)
            if error.retry_after is not None:
                response["Retry-After"] = str(error.retry_after)
    return _chat_headers(response, origin)


def _chat_headers(response, origin=None):
    if origin is not None:
        response["Access-Control-Allow-Origin"] = origin
        response["Access-Control-Expose-Headers"] = "Retry-After"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    patch_vary_headers(response, ("Origin", "Sec-Fetch-Site"))
    return response


chat_api.uses_widget_origin_policy = True
