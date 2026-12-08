"""Combined public URLconf for runtime /openapi/ (excludes S2S internal routes)."""

from django.urls import include, path

from apps.activities.urls import classroom_urlpatterns as classroom_activity_urlpatterns

_CLASSROOM_PREFIX = "api/classroom/"

urlpatterns = [
    path("api/auth/", include("apps.authentication.urls")),
    path("api/auth/", include("apps.accounts.urls")),
    path(_CLASSROOM_PREFIX, include("apps.courses.urls")),
    path(_CLASSROOM_PREFIX, include("apps.groups.urls")),
    path(_CLASSROOM_PREFIX, include(classroom_activity_urlpatterns)),
    path("api/work/", include("apps.projects.urls")),
    path("api/work/", include("apps.sprints.urls")),
    path("api/work/", include("apps.tasks.urls")),
    path("api/work/", include("apps.collaboration.urls")),
    path("api/work/", include("apps.integrations.urls")),
]
