from drf_spectacular.utils import extend_schema, extend_schema_view, inline_serializer
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

from apps.accounts.serializers.avatars import AvatarConfirmSerializer, AvatarPresignSerializer
from apps.accounts.services.avatars import confirm_avatar, delete_avatar, presign_avatar

_AVATAR_UPLOAD_SCOPE = "avatar_upload"


@extend_schema_view(
    post=extend_schema(
        responses=inline_serializer(
            "AvatarPresignData",
            fields={
                "upload_url": serializers.URLField(),
                "public_url": serializers.URLField(),
                "file_key": serializers.CharField(),
                "headers": serializers.DictField(child=serializers.CharField()),
                "expires_in": serializers.IntegerField(),
            },
        )
    )
)
class AvatarPresignView(GenericAPIView):
    serializer_class = AvatarPresignSerializer
    throttle_scope = _AVATAR_UPLOAD_SCOPE
    success_message = "Khởi tạo URL tải ảnh đại diện thành công."

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(presign_avatar(request, serializer.validated_data))


@extend_schema_view(
    post=extend_schema(
        responses=inline_serializer(
            "AvatarConfirmData",
            fields={
                "avatar_url": serializers.URLField(),
            },
        )
    )
)
class AvatarConfirmView(GenericAPIView):
    serializer_class = AvatarConfirmSerializer
    throttle_scope = _AVATAR_UPLOAD_SCOPE
    success_message = "Cập nhật ảnh đại diện thành công."

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(confirm_avatar(request, serializer.validated_data["file_key"]))


@extend_schema_view(
    delete=extend_schema(
        request=None,
        responses={
            200: inline_serializer(
                "AvatarDeleteData",
                fields={
                    "avatar_url": serializers.URLField(allow_null=True),
                },
            )
        },
    )
)
class AvatarDeleteView(GenericAPIView):
    serializer_class = AvatarConfirmSerializer
    http_method_names = ["delete", "options"]
    throttle_scope = _AVATAR_UPLOAD_SCOPE
    success_message = "Đã xóa ảnh đại diện."

    def delete(self, request):
        return Response(delete_avatar(request))
