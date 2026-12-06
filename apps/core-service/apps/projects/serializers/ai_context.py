"""Validation đầu vào và biểu diễn context có giới hạn cho AI."""

import re

from rest_framework import serializers

from common.content import clean_content
from common.errors import CoreAPIError
from common.renderers import InternalJSONRenderer
from common.serialization import json_value
from common.serializers import StrictInputSerializer

MAX_CONTEXT_BYTES = 65536
REDACTIONS = (
    re.compile(r"-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----", re.S),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.I),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+)\b"),
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\b(?:password|secret|token|api[_-]?key)\s*[:=]\s*\S+", re.I),
)


class AIAuthorizeInputSerializer(StrictInputSerializer):
    action = serializers.ChoiceField(choices=["ai.analyze"])
    intent = serializers.ChoiceField(choices=["chat_context"])


class TargetSerializer(StrictInputSerializer):
    target_type = serializers.ChoiceField(choices=["project", "task", "sprint"])
    target_id = serializers.UUIDField()


class ContextTargetSerializer(TargetSerializer):
    domain = serializers.ChoiceField(
        choices=[
            "project",
            "tasks",
            "task",
            "team",
            "progress",
            "sprints",
            "sprint",
            "comments",
            "permissions",
        ]
    )


class ContextQuerySerializer(StrictInputSerializer):
    task_id = serializers.UUIDField(required=False)
    sprint_id = serializers.UUIDField(required=False)
    state_id = serializers.UUIDField(required=False)
    assignee_id = serializers.UUIDField(required=False)
    search = serializers.CharField(required=False, allow_blank=True, max_length=200)
    priority = serializers.ChoiceField(choices=["LOW", "MEDIUM", "HIGH", "URGENT"], required=False)
    is_blocked = serializers.BooleanField(required=False)
    due_date_from = serializers.DateField(required=False)
    due_date_to = serializers.DateField(required=False)
    include_details = serializers.BooleanField(required=False)
    page = serializers.IntegerField(min_value=1, max_value=1000, required=False)
    page_size = serializers.IntegerField(min_value=1, max_value=50, required=False)

    def validate(self, attrs):
        domain = self.context["domain"]
        allowed = {
            "tasks": {
                "search",
                "state_id",
                "assignee_id",
                "sprint_id",
                "priority",
                "is_blocked",
                "due_date_from",
                "due_date_to",
                "include_details",
                "page",
                "page_size",
            },
            "task": {"task_id"},
            "sprint": {"sprint_id"},
            "sprints": {"page", "page_size"},
            "comments": {"task_id", "page", "page_size"},
            "progress": {"sprint_id"},
        }.get(domain, set())
        if set(attrs) - allowed:
            raise serializers.ValidationError("Tham số không phù hợp với loại dữ liệu đã chọn.")
        if self.context["target_type"] != "project" and attrs:
            raise serializers.ValidationError("Tham số bổ sung chỉ áp dụng khi chọn dự án.")
        required = {"task": "task_id", "comments": "task_id", "sprint": "sprint_id"}.get(domain)
        if self.context["target_type"] == "project" and required and required not in attrs:
            raise serializers.ValidationError({required: "Vui lòng chọn nội dung cần đọc."})
        if (
            attrs.get("due_date_from")
            and attrs.get("due_date_to")
            and attrs["due_date_from"] > attrs["due_date_to"]
        ):
            raise serializers.ValidationError("Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
        return attrs


class AIAuthorizeResultSerializer(serializers.Serializer):
    target_type = serializers.CharField()
    target_id = serializers.UUIDField()
    action = serializers.CharField()
    allowed = serializers.BooleanField()


class TaskSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField(max_length=300)
    status = serializers.CharField(max_length=100)
    priority = serializers.CharField(max_length=100)
    deadline = serializers.DateField(allow_null=True)
    estimate_points = serializers.FloatField(allow_null=True, min_value=0)

    def to_representation(self, instance):
        representation = self.context["representation"]
        return super().to_representation(
            {**instance, "title": representation.text(instance["title"], 300)}
        )


class SprintSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField(max_length=200)
    status = serializers.ChoiceField(choices=["DRAFT", "ACTIVE", "COMPLETED"])
    deadline = serializers.DateField(allow_null=True)

    def to_representation(self, instance):
        representation = self.context["representation"]
        return super().to_representation(
            {**instance, "name": representation.text(instance["name"], 200)}
        )


class WorkflowStateContextSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    group = serializers.CharField()
    is_default = serializers.BooleanField()


class ProjectContextSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=False)
    identifier = serializers.CharField(required=False)
    version = serializers.IntegerField(required=False)
    start_date = serializers.DateField(required=False, allow_null=True)
    end_date = serializers.DateField(required=False, allow_null=True)
    default_state_id = serializers.UUIDField(required=False, allow_null=True)
    workflow_states = WorkflowStateContextSerializer(many=True, required=False)

    id = serializers.UUIDField()
    name = serializers.CharField(max_length=200)
    description = serializers.CharField(max_length=4000, allow_blank=True)
    goals = serializers.CharField(max_length=4000, allow_blank=True)
    deadline = serializers.DateField(allow_null=True)
    tasks = TaskSummarySerializer(many=True)
    sprints = SprintSummarySerializer(many=True)

    def to_representation(self, instance):
        representation = self.context["representation"]
        return super().to_representation(
            {
                **instance,
                "name": representation.text(instance["name"], 200),
                "description": representation.text(instance["description"], 4000),
                "goals": representation.text(instance["goals"], 4000),
                "tasks": representation.items(instance["tasks"]),
                "sprints": representation.items(instance["sprints"]),
            }
        )


class TaskContextSerializer(TaskSummarySerializer):
    code = serializers.CharField(required=False)
    version = serializers.IntegerField(required=False)
    state_id = serializers.UUIDField(required=False)
    parent_id = serializers.UUIDField(required=False, allow_null=True)
    sprint_id = serializers.UUIDField(required=False, allow_null=True)
    assignee_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    is_blocked = serializers.BooleanField(required=False)

    project_id = serializers.UUIDField()
    description = serializers.CharField(max_length=4000, allow_blank=True, required=False)
    dependencies = serializers.ListField(
        child=serializers.UUIDField(), max_length=100, required=False
    )
    acceptance_criteria = serializers.CharField(max_length=4000, allow_blank=True, required=False)

    def to_representation(self, instance):
        representation = self.context["representation"]
        payload = dict(instance)
        if "description" in payload:
            payload["description"] = representation.text(payload["description"], 4000)
        if "acceptance_criteria" in payload:
            payload["acceptance_criteria"] = representation.text(
                payload["acceptance_criteria"], 4000
            )
        if "dependencies" in payload:
            payload["dependencies"] = representation.items(payload["dependencies"])
        return super().to_representation(payload)


class TeamMemberContextSerializer(serializers.Serializer):
    display_name = serializers.CharField(required=False, allow_blank=True)
    role = serializers.CharField(required=False)
    status = serializers.CharField(required=False)

    user_id = serializers.UUIDField()
    capacity = serializers.FloatField(min_value=0)
    workload = serializers.FloatField(min_value=0)
    assigned_task_count = serializers.IntegerField(min_value=0, required=False)
    completed_task_count = serializers.IntegerField(min_value=0, required=False)
    in_progress_task_count = serializers.IntegerField(min_value=0, required=False)
    unstarted_task_count = serializers.IntegerField(min_value=0, required=False)
    blocked_task_count = serializers.IntegerField(min_value=0, required=False)
    overdue_task_count = serializers.IntegerField(min_value=0, required=False)


class TeamContextSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=False)
    capacity_unit = serializers.CharField(required=False)
    workload_unit = serializers.CharField(required=False)

    members = TeamMemberContextSerializer(many=True)
    capacity = serializers.FloatField(min_value=0)
    workload = serializers.FloatField(min_value=0)

    def to_representation(self, instance):
        return super().to_representation(
            {
                **instance,
                "members": self.context["representation"].items(instance["members"]),
            }
        )


class ProgressMetricSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    value = serializers.FloatField(allow_null=True)
    unit = serializers.CharField(max_length=100)
    observed_at = serializers.DateTimeField()


class ProgressContextSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=False)
    sprint_id = serializers.UUIDField(required=False, allow_null=True)

    metrics = ProgressMetricSerializer(many=True)
    blocked_tasks = TaskSummarySerializer(many=True)
    completed_tasks = serializers.IntegerField(min_value=0)
    total_tasks = serializers.IntegerField(min_value=0)
    as_of = serializers.DateTimeField()

    def to_representation(self, instance):
        representation = self.context["representation"]
        return super().to_representation(
            {
                **instance,
                "metrics": representation.items(instance["metrics"]),
                "blocked_tasks": representation.items(instance["blocked_tasks"]),
            }
        )


class SprintContextSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    project_id = serializers.UUIDField()
    name = serializers.CharField()
    goal = serializers.CharField(allow_blank=True)
    status = serializers.CharField()
    version = serializers.IntegerField()
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    task_ids = serializers.ListField(child=serializers.UUIDField())


class CommentContextSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    project_id = serializers.UUIDField()
    task_id = serializers.UUIDField()
    user_id = serializers.UUIDField()
    content = serializers.CharField(allow_blank=True)
    mention_ids = serializers.ListField(child=serializers.UUIDField())
    created_at = serializers.DateTimeField()


class ContextPageSerializer(serializers.Serializer):
    project_id = serializers.UUIDField()
    total = serializers.IntegerField()
    page = serializers.IntegerField()
    page_size = serializers.IntegerField()
    has_more = serializers.BooleanField()
    complete = serializers.BooleanField()


class TaskPageSerializer(ContextPageSerializer):
    items = TaskContextSerializer(many=True)


class SprintPageSerializer(ContextPageSerializer):
    items = SprintContextSerializer(many=True)


class CommentPageSerializer(ContextPageSerializer):
    task_id = serializers.UUIDField()
    items = CommentContextSerializer(many=True)


class ActionPermissionsContextSerializer(serializers.Serializer):
    project_id = serializers.UUIDField()
    actor_id = serializers.UUIDField()
    actions = serializers.DictField(child=serializers.BooleanField())
    allowed_actions = serializers.ListField(child=serializers.CharField())


class ContextDocumentSerializer(serializers.Serializer):
    domain = serializers.ChoiceField(
        choices=[
            "project",
            "tasks",
            "task",
            "team",
            "progress",
            "sprints",
            "sprint",
            "comments",
            "permissions",
        ]
    )
    as_of = serializers.DateTimeField()
    status = serializers.ChoiceField(
        choices=["available", "partial", "missing", "stale", "unavailable"]
    )
    source_version = serializers.CharField(allow_null=True, max_length=100)
    data = serializers.DictField()
    warning = serializers.CharField(allow_null=True, max_length=500)

    def to_representation(self, instance):
        representation = ContextRepresentation()
        for reason in instance.get("warnings", []):
            representation.partial(reason)
        domain = instance["domain"]
        stale = instance["status"] == "stale"
        data = (
            instance["data"]
            if stale
            else DATA_SERIALIZERS[domain](
                instance["data"], context={"representation": representation}
            ).data
        )
        data = representation.clean(data)
        document = json_value(
            super().to_representation({**instance, "data": data, "warning": None})
        )
        renderer = InternalJSONRenderer()
        while True:
            if representation.reasons and not stale:
                document["status"] = "partial"
            if stale:
                document["warning"] = " ".join(instance.get("warnings", []))[:500] or None
            unit = (
                "Năng lực tính bằng giờ/tuần; khối lượng còn lại tính bằng điểm ước lượng. "
                if domain == "team"
                else ""
            )
            if not stale:
                document["warning"] = (unit + " ".join(representation.reasons))[
                    :500
                ].strip() or None
            if len(renderer.render(document)) <= MAX_CONTEXT_BYTES:
                return document
            arrays = [
                value for value in document["data"].values() if isinstance(value, list) and value
            ]
            if not arrays:
                raise CoreAPIError(
                    "CONTEXT_TOO_LARGE",
                    "Dữ liệu quá lớn để phân tích. Vui lòng thu gọn nội dung.",
                    422,
                )
            if domain in {"tasks", "sprints", "comments"}:
                raise CoreAPIError(
                    "CONTEXT_TOO_LARGE", "Dữ liệu quá lớn. Vui lòng giảm số mục mỗi trang.", 422
                )
            max(arrays, key=lambda value: len(renderer.render(value))).pop()
            if "complete" in document["data"]:
                document["data"]["complete"] = False
                document["data"]["has_more"] = True
            representation.partial("Một số nội dung đã được rút gọn để giới hạn dung lượng.")


DATA_SERIALIZERS = {
    "project": ProjectContextSerializer,
    "task": TaskContextSerializer,
    "team": TeamContextSerializer,
    "progress": ProgressContextSerializer,
    "tasks": TaskPageSerializer,
    "sprints": SprintPageSerializer,
    "sprint": SprintContextSerializer,
    "comments": CommentPageSerializer,
    "permissions": ActionPermissionsContextSerializer,
}


class ContextRepresentation:
    """Allowlist, lọc văn bản và cắt dữ liệu; không thực hiện truy vấn."""

    def __init__(self):
        self.reasons = []

    def partial(self, reason):
        if reason not in self.reasons:
            self.reasons.append(reason)

    def text(self, value, limit):
        _, value, _ = clean_content(value or "")
        for pattern in REDACTIONS:
            value, count = pattern.subn("[đã ẩn]", value)
            if count:
                self.partial("Đã ẩn thông tin cá nhân hoặc thông tin xác thực.")
        if len(value) > limit:
            self.partial("Một số nội dung đã được rút gọn.")
        return value[:limit]

    def clean(self, value):
        if isinstance(value, str):
            return self.text(value, 4000)
        if isinstance(value, dict):
            return {key: self.clean(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self.clean(item) for item in self.items(value)]
        return value

    def items(self, rows):
        if len(rows) > 100:
            self.partial("Danh sách đã được giới hạn ở 100 mục.")
        return rows[:100]
