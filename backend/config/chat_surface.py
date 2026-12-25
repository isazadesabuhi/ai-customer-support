from django.conf import settings


def chat_surface_enabled():
    return settings.CHAT_PILOT_ENABLED and (
        getattr(settings, "DJANGO_ENV", None) != "production"
        or settings.CHAT_PUBLIC_RELEASE_APPROVED
    )


def chat_request_enabled(request):
    return chat_surface_enabled() and (
        getattr(settings, "DJANGO_ENV", None) != "production" or request.is_secure()
    )
