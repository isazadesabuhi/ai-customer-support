"""Project URL configuration."""

from django.urls import include, path

urlpatterns = [
    path("api/health/", include("config.health_urls")),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("support.urls")),
]
