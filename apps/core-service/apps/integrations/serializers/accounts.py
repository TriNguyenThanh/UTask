import re

from rest_framework import serializers

from common.serializers import StrictInputSerializer

_GITHUB_USERNAME_RE = re.compile(r"^(?!.*--)[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


class UsernameInputSerializer(StrictInputSerializer):
    github_username = serializers.CharField(
        max_length=39,
        allow_null=True,
        allow_blank=False,
        error_messages={"blank": "Vui lòng nhập tên tài khoản GitHub của bạn."},
    )

    def validate_github_username(self, value):
        if value is not None and not _GITHUB_USERNAME_RE.match(value):
            raise serializers.ValidationError(
                "Tên tài khoản GitHub chỉ gồm chữ cái, số hoặc dấu gạch nối đơn (tối đa 39 ký tự)."
            )
        return value


class MappingSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    github_username = serializers.CharField(allow_null=True)
    is_github_verified = serializers.BooleanField()


class RequestedSerializer(serializers.Serializer):
    project_id = serializers.UUIDField()
    user_id = serializers.UUIDField()
    requested_by_user_id = serializers.UUIDField()
