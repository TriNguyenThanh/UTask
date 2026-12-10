"""Public Work domain URLconf for runtime /api/work/openapi/ (excludes S2S routes)."""

from django.urls import include, path

urlpatterns = [
    path("", include("apps.projects.urls")),
    path("", include("apps.sprints.urls")),
    path("", include("apps.tasks.urls")),
    path("", include("apps.collaboration.urls")),
    path("", include("apps.integrations.urls")),
]
