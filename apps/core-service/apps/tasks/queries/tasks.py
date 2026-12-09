from django.apps import apps
from django.db.models import Count, Exists, IntegerField, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce
from rest_framework.exceptions import NotFound

from apps.accounts.interface import get_user_profiles
from apps.groups.interface import get_teacher_group_ids
from apps.projects.models import ProjectMember
from apps.projects.permissions import active_member
from apps.projects.queries import visible_project
from apps.tasks.models import Epic, Label, Task, TaskAssignment, TaskLabel, TaskRelation
from common.errors import CoreAPIError

_VIRTUAL_TASK_FIELDS = frozenset(
    {
        "code",
        "assignee_ids",
        "label_ids",
        "subtasks_count",
        "comments_count",
        "attachments_count",
    }
)


def _apply_task_projection(queryset, fields, expand):
    columns = (fields - _VIRTUAL_TASK_FIELDS) | {"id", "created_at"}
    if "code" in fields:
        columns.update({"sequence_id", "project__identifier"})
        queryset = queryset.select_related("project")
    for relation in {"state", "epic"} & expand:
        columns.add(relation)
        queryset = queryset.select_related(relation)
    if "assignee_ids" in fields or "assignees" in expand:
        queryset = queryset.prefetch_related(
            Prefetch("assignments", queryset=TaskAssignment.objects.only("task_id", "user_id"))
        )
    if "label_ids" in fields or "labels" in expand:
        labels = TaskLabel.objects.select_related("label")
        label_columns = (
            ("task_id", "label")
            if "labels" in expand
            else ("task_id", "label_id", "label__deleted_at")
        )
        queryset = queryset.prefetch_related(
            Prefetch("task_labels", queryset=labels.only(*label_columns))
        )
    return queryset.only(*columns)


def _task_count_subjects():
    subjects = [
        (
            "subtasks_count",
            Task.objects.filter(parent_id=OuterRef("pk"), deleted_at__isnull=True),
            "parent_id",
        )
    ]
    if apps.is_installed("apps.collaboration"):
        subjects.extend(
            [
                (
                    "comments_count",
                    apps.get_model("collaboration", "Comment").objects.filter(
                        task_id=OuterRef("pk"), deleted_at__isnull=True
                    ),
                    "task_id",
                ),
                (
                    "attachments_count",
                    apps.get_model("collaboration", "Attachment").objects.filter(
                        task_id=OuterRef("pk"), status="CONFIRMED", deleted_at__isnull=True
                    ),
                    "task_id",
                ),
            ]
        )
    return subjects


def _annotate_task_counts(queryset, fields):
    for name, rows, subject in _task_count_subjects():
        if fields is not None and name not in fields:
            continue
        count = rows.order_by().values(subject).annotate(n=Count("pk")).values("n")
        queryset = queryset.annotate(
            **{name: Coalesce(Subquery(count, output_field=IntegerField()), Value(0))}
        )
    return queryset


def task_queryset(*, fields=None, expand=frozenset()):
    queryset = Task.objects.all()
    if fields is None:
        # Detail and command callers retain their complete representation.
        queryset = queryset.select_related("project", "state", "epic").prefetch_related(
            "assignments",
            Prefetch("task_labels", queryset=TaskLabel.objects.select_related("label")),
        )
    else:
        queryset = _apply_task_projection(queryset, fields, expand)
    return _annotate_task_counts(queryset, fields)


TASK_NOT_FOUND_MESSAGE = "Không tìm thấy công việc yêu cầu."


def visible_task(actor, task_id, *, for_write=False, deleted=False, hydrate=True):
    member_scope = ProjectMember.objects.filter(
        project_id=OuterRef("project_id"),
        user_id=actor.id,
        status="ACTIVE",
    )
    base_qs = (
        task_queryset()
        if hydrate
        else Task.objects.select_related("project").only(
            "id", "project_id", "deleted_at", "project__classroom_group_id"
        )
    )
    task = (
        base_qs.filter(project__deleted_at__isnull=True, pk=task_id)
        .annotate(_is_member=Exists(member_scope))
        .first()
    )
    if task is None:
        raise NotFound(TASK_NOT_FOUND_MESSAGE)
    if not task._is_member:
        groups = {str(group_id) for group_id in get_teacher_group_ids(actor)}
        if task.project.classroom_group_id not in groups:
            raise NotFound(TASK_NOT_FOUND_MESSAGE)
        if for_write:
            raise CoreAPIError(
                "TEACHER_MUTATION_RESTRICTED",
                "Giảng viên chỉ có quyền xem nội dung hoặc gửi nhận xét.",
                403,
            )
    if task.deleted_at and not deleted:
        raise NotFound(TASK_NOT_FOUND_MESSAGE)
    return task


def project_tasks(actor, project_id, *, status="active", fields=None, expand=None):
    project = visible_project(actor, project_id)
    if status not in {"active", "archived", "deleted", "all"}:
        raise CoreAPIError("VALIDATION_ERROR", "Trạng thái công việc không hợp lệ.")
    from apps.tasks.serializers.presentation import validate_task_projection
    from apps.tasks.serializers.tasks import TaskSerializer

    field_names, expansions = validate_task_projection(fields=fields, expand=expand)
    if field_names is None:
        field_names = set(TaskSerializer.Meta.fields)
    rows = task_queryset(fields=field_names, expand=expansions).filter(project=project)
    if status == "deleted":
        member = active_member(project, actor)
        if member is None or member.role != "LEADER":
            raise CoreAPIError(
                "LEADER_PERMISSION_REQUIRED",
                "Chỉ trưởng nhóm mới có quyền xem danh sách công việc đã xóa.",
                403,
            )
        return rows.filter(deleted_at__isnull=False)
    rows = rows.filter(deleted_at__isnull=True)
    if status != "all":
        rows = rows.filter(archived_at__isnull=status == "active")
    return rows


def detail_expansions(task, expansions):
    detail = {}

    def bounded(query):
        rows = list(query[:101])
        if len(rows) > 100:
            raise CoreAPIError(
                "INVALID_OPERATION",
                "Chi tiết công việc chỉ hiển thị tối đa 100 mục cho mỗi quan hệ liên kết; "
                "vui lòng dùng danh sách phân trang để xem toàn bộ.",
            )
        return rows

    if "subtasks" in expansions:
        detail["subtasks"] = bounded(
            task_queryset()
            .filter(parent=task, project_id=task.project_id, deleted_at__isnull=True)
            .order_by("created_at", "id")
        )
    if "relations" in expansions:
        detail["relations"] = bounded(
            TaskRelation.objects.filter(
                Q(task=task) | Q(related_task=task),
                deleted_at__isnull=True,
                task__deleted_at__isnull=True,
                related_task__deleted_at__isnull=True,
            )
            .select_related("task__project", "related_task__project")
            .order_by("created_at", "id")
        )
    if "attachments" in expansions:
        from apps.collaboration.models import Attachment

        detail["attachments"] = bounded(
            Attachment.objects.filter(
                task=task, status="CONFIRMED", deleted_at__isnull=True
            ).order_by("created_at", "id")
        )
    if "github_links" in expansions:
        if not apps.is_installed("apps.integrations"):
            raise CoreAPIError(
                "INTEGRATION_COMMAND_UNAVAILABLE",
                "Tính năng liên kết GitHub hiện chưa khả dụng.",
                503,
            )
        detail["github_links"] = bounded(
            apps.get_model("integrations", "TaskGitHubLink")
            .objects.filter(task=task, confirmation_status="CONFIRMED", deleted_at__isnull=True)
            .order_by("id")
        )
    return detail


def user_profiles(user_ids):
    ids = set(user_ids)
    if not ids:
        return {}
    return get_user_profiles(ids)


def project_metadata(project, kind):
    model = Label if kind == "label" else Epic
    return model.objects.filter(project=project, deleted_at__isnull=True)
