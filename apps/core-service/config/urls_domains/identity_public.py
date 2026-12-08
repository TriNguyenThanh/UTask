"""Public Identity domain URLconf for runtime /api/auth/openapi/ (excludes S2S routes)."""

from django.urls import include, path

urlpatterns = [
    path("", include("apps.authentication.urls")),
    path("", include("apps.accounts.urls")),
]
