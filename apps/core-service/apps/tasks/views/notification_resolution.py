"""HTTP adapter for the current Work notification resolver."""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from apps.accounts.interface import get_user_profiles
from apps.tasks.queries.notifications import resolve_notification, valid_id
from apps.tasks.serializers.notifications import (
    NotificationResolutionBatchSerializer,
    NotificationResolutionSerializer,
)
from common.permissions import NotificationServicePermission
from common.views import InternalReadView


@extend_schema(exclude=True)
class NotificationResolutionView(InternalReadView):
    authentication_classes = []
    permission_classes = [NotificationServicePermission]

    def post(self, request):
        if isinstance(request.data, dict) and "items" in request.data:
            serializer = NotificationResolutionBatchSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            items = serializer.validated_data["items"]
            project_cache = {}
            actor_ids = [
                actor_uid
                for item in items
                if (actor_uid := valid_id(item["data"].get("actor_user_id"))) is not None
            ]
            actor_cache = get_user_profiles(actor_ids)
            for actor_uid in actor_ids:
                actor_cache.setdefault(actor_uid, None)
            return Response(
                {
                    "results": [
                        resolve_notification(
                            **item, project_cache=project_cache, actor_cache=actor_cache
                        )
                        for item in items
                    ]
                }
            )
        serializer = NotificationResolutionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(resolve_notification(**serializer.validated_data))
