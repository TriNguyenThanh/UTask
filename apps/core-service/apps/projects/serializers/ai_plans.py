"""Serializers for Work AI chat plan verification and atomic application."""

from rest_framework import serializers

from common.serializers import StrictInputSerializer


class ApplyChatPlanInputSerializer(StrictInputSerializer):
    plan_id = serializers.UUIDField()
    version = serializers.IntegerField(min_value=1, max_value=100000)
    digest = serializers.RegexField(
        r"^[0-9a-f]{64}$",
        error_messages={"invalid": "Chữ ký kiểm tra kế hoạch không đúng định dạng hợp lệ."},
    )


class AppliedActionResultSerializer(serializers.Serializer):
    action_id = serializers.CharField()
    type = serializers.ChoiceField(
        choices=[
            "create_task",
            "update_task",
            "create_sprint",
            "update_sprint",
            "start_sprint",
            "complete_sprint",
            "add_comment",
        ]
    )
    resource_type = serializers.ChoiceField(choices=["task", "sprint", "comment"])
    resource_id = serializers.UUIDField()
    version = serializers.IntegerField(allow_null=True, required=False)
    task_code = serializers.CharField(allow_null=True, required=False)
    title = serializers.CharField(allow_null=True, required=False)


class ApplyChatPlanResultSerializer(serializers.Serializer):
    plan_id = serializers.UUIDField()
    project_id = serializers.UUIDField()
    version = serializers.IntegerField()
    digest = serializers.CharField()
    applied_at = serializers.DateTimeField()
    board_revision = serializers.IntegerField()
    applied_count = serializers.IntegerField()
    results = AppliedActionResultSerializer(many=True)
