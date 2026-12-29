from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .chat_limits import admit_visitor_request
from .chat_sessions import ChatError
from .chat_views import read_chat_fields
from .feedback import submit_feedback
from .models import CommunicationChannel


@csrf_exempt
@require_POST
@never_cache
def customer_feedback(request):
    origin = request.headers.get("Origin")
    same_origin = request.build_absolute_uri("/").removesuffix("/")
    if (
        (
            getattr(settings, "DJANGO_ENV", None) == "production"
            and not request.is_secure()
        )
        or not origin
        or origin not in {same_origin, *settings.CORS_ALLOWED_ORIGINS}
    ):
        return JsonResponse({"code": "feedback_unavailable"}, status=404)
    if delay := admit_visitor_request(request):
        return JsonResponse(
            {"code": "rate_limit"}, status=429, headers={"Retry-After": str(delay)}
        )
    try:
        body = read_chat_fields(request, {"proof", "rating"}, optional=("comment",))
        created = submit_feedback(
            body["proof"],
            body["rating"],
            body.get("comment", ""),
            channel=CommunicationChannel.EMAIL,
        )
    except ChatError as error:
        return JsonResponse({"code": error.code}, status=error.status)
    return JsonResponse({"submitted": True}, status=201 if created else 200)
