"""Combined public URLconf for runtime /openapi/ (excludes S2S internal routes)."""

from django.urls import include, path

from apps.activities.urls import classroom_urlpatterns as classroom_activity_urlpatterns

_CLASSROOM_PREFIX = "api/classroom/"
_WORK_PREFIX = "api/work/"

urlpatterns = [
    path("api/auth/", include("apps.authentication.urls")),
    path("api/auth/", include("apps.accounts.urls")),
    path(_CLASSROOM_PREFIX, include("apps.courses.urls")),
    path(_CLASSROOM_PREFIX, include("apps.groups.urls")),
    path(_CLASSROOM_PREFIX, include(classroom_activity_urlpatterns)),
    path(_WORK_PREFIX, include("apps.projects.urls")),
    path(_WORK_PREFIX, include("apps.sprints.urls")),
    path(_WORK_PREFIX, include("apps.tasks.urls")),
    path(_WORK_PREFIX, include("apps.collaboration.urls")),
    path(_WORK_PREFIX, include("apps.integrations.urls")),
]
