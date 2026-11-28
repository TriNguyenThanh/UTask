from datetime import timedelta
from uuid import UUID

from django.apps import apps
from django.db import connection
from django.db.models import Count, IntegerField, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.accounts.interface import get_user_profiles
from apps.collaboration.models import Comment
from apps.groups.interface import get_teacher_group_ids
from apps.messaging.models import IdempotencyRecord, IdempotencyStatus
from apps.projects.models import Project, ProjectMember
from apps.projects.queries import visible_project
from apps.tasks.models import Epic, Label, Task, TaskAssignment, TaskLabel, TaskRelation
from common.errors import CoreAPIError


def task_queryset(*, fields=None, expand=frozenset()):
    queryset = Task.objects.all()
    if fields is None:
        # Detail and command callers retain their complete representation.
        queryset = queryset.select_related("project", "state", "epic").prefetch_related(
            "assignments",
            Prefetch("task_labels", queryset=TaskLabel.objects.select_related("label")),
        )
    else:
        virtual = {
            "code",
            "assignee_ids",
            "label_ids",
            "subtasks_count",
            "comments_count",
            "attachments_count",
        }
        columns = (fields - virtual) | {"id", "created_at"}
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
            labels = (
                labels.only("task_id", "label")
                if "labels" in expand
                else labels.only("task_id", "label_id", "label__deleted_at")
            )
            queryset = queryset.prefetch_related(Prefetch("task_labels", queryset=labels))
        queryset = queryset.only(*columns)
    subjects = [
        (
            "subtasks_count",
            Task.objects.filter(parent_id=OuterRef("pk"), deleted_at__isnull=True),
            "parent_id",
        )
    ]
    if apps.is_installed("apps.collaboration"):
        subjects += [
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
    for name, rows, subject in subjects:
        if fields is not None and name not in fields:
            continue
        count = rows.order_by().values(subject).annotate(n=Count("pk")).values("n")
        queryset = queryset.annotate(
            **{name: Coalesce(Subquery(count, output_field=IntegerField()), Value(0))}
        )
    return queryset


def visible_task(actor, task_id, *, for_write=False, deleted=False):
    scoped = Task.objects.filter(project__deleted_at__isnull=True)
    member_scope = ProjectMember.objects.filter(user_id=actor.id, status="ACTIVE").values(
        "project_id"
    )
    task = scoped.filter(project_id__in=member_scope, pk=task_id).first()
    if task is None:
        groups = [str(group_id) for group_id in get_teacher_group_ids(actor)]
        task = scoped.filter(project__classroom_group_id__in=groups, pk=task_id).first()
        if task is not None and for_write:
            raise CoreAPIError(
                "TEACHER_MUTATION_RESTRICTED",
                "Giảng viên chỉ có quyền xem nội dung hoặc gửi nhận xét.",
                403,
            )
    if task is None or (task.deleted_at and not deleted):
        raise NotFound("Không tìm thấy công việc yêu cầu.")
    return task_queryset().get(pk=task.pk)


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


def applied_local_ids(project_id, proposal_id, requested):
    return set(
        Task.objects.filter(
            project_id=project_id, ai_proposal_id=proposal_id, ai_local_id__in=requested
        ).values_list("ai_local_id", flat=True)
    )


def applied_action_receipt(project_id, proposal_id, item_id):
    return IdempotencyRecord.objects.filter(
        status=IdempotencyStatus.COMPLETED,
        ai_proposal_id=proposal_id,
        ai_item_id=item_id,
        response_body__data__project_id=str(project_id),
    ).first()


def ai_operation(project_id, operation_id):
    receipt = IdempotencyRecord.objects.filter(
        status=IdempotencyStatus.COMPLETED,
        operation_id=operation_id,
        response_body__success=True,
        response_body__data__project_id=str(project_id),
        response_body__data__proposal_id__isnull=False,
    ).first()
    if receipt is None:
        raise NotFound("Không tìm thấy thao tác đề xuất trí tuệ nhân tạo yêu cầu.")
    return receipt


EVENT_TASK_ASSIGNED = "task.assigned"
EVENT_TASK_TRANSITIONED = "task.transitioned"
EVENT_TASK_DEADLINE_REMINDER = "task.deadline.reminder"
EVENT_COMMENT_MENTIONS_ADDED = "comment.mentions.added"
EVENT_TEACHER_FEEDBACK_ADDED = "teacher.feedback.added"
COMMENT_EVENT_TYPES = frozenset({EVENT_COMMENT_MENTIONS_ADDED, EVENT_TEACHER_FEEDBACK_ADDED})

EVENT_TITLES = {
    EVENT_TASK_ASSIGNED: "Bạn được giao công việc",
    EVENT_TASK_TRANSITIONED: "Công việc đã chuyển trạng thái",
    EVENT_TASK_DEADLINE_REMINDER: "Nhắc hạn công việc",
    EVENT_COMMENT_MENTIONS_ADDED: "Bạn được nhắc tên trong bình luận",
    EVENT_TEACHER_FEEDBACK_ADDED: "Giảng viên đã gửi nhận xét",
}
PRIORITY_LABELS = {
    Task.Priority.LOW: "Thấp",
    Task.Priority.MEDIUM: "Trung bình",
    Task.Priority.HIGH: "Cao",
    Task.Priority.URGENT: "Khẩn cấp",
}
COMMENT_EXCERPT_LIMIT = 280
DENIED = {"eligible": False, "title": "", "body": "", "target": None, "context": None}


def _clean_excerpt(comment: Comment) -> str:
    raw = (comment.content_stripped or "").strip()
    if not raw and comment.content_html:
        from common.content import clean_content

        _, raw, _ = clean_content(comment.content_html)
    normalized = " ".join(raw.split())
    if len(normalized) <= COMMENT_EXCERPT_LIMIT:
        return normalized
    return normalized[: COMMENT_EXCERPT_LIMIT - 1].rstrip() + "…"


def _resolve_actor_summary(actor_uid, actor_cache: dict) -> dict | None:
    if actor_uid is None:
        return None
    if actor_uid not in actor_cache:
        profiles = get_user_profiles([actor_uid])
        actor_cache[actor_uid] = profiles.get(actor_uid)
    profile = actor_cache.get(actor_uid)
    if not profile:
        return None
    display_name = (profile.get("display_name") or profile.get("username") or "").strip()[:200]
    if not display_name:
        return None
    return {"user_id": str(actor_uid), "display_name": display_name}


def _single_line(value: str, limit: int = 180) -> str:
    return " ".join((value or "").split())[:limit]


def _format_due_date(iso_date: str | None) -> str | None:
    if not iso_date:
        return None
    parts = iso_date.split("-")
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        return f"{parts[2]}/{parts[1]}/{parts[0]}"
    return iso_date


def _format_task_meta(task: dict, *, include_due: bool = True) -> str:
    meta = [
        f"Trạng thái: {task['state_name']}",
        f"Độ ưu tiên: {task['priority_label']}",
    ]
    due_label = _format_due_date(task["due_date"]) if include_due else None
    if due_label:
        meta.append(f"Hạn chót: {due_label}")
    return " | ".join(meta)


def _format_notification_title(context: dict) -> str:
    event_type = context["event_type"]
    task = context["task"]
    prefix = task["issue_key"] if task else context["project"]["identifier"]
    if event_type == EVENT_TASK_TRANSITIONED and task:
        raw = f"[{prefix}] Công việc đã chuyển sang {task['state_name']}"
    elif event_type == EVENT_TASK_DEADLINE_REMINDER and task and task["due_date"]:
        raw = f"[{prefix}] Nhắc hạn công việc ({_format_due_date(task['due_date'])})"
    else:
        raw = f"[{prefix}] {EVENT_TITLES[event_type]}"
    return _single_line(raw)


def _format_task_notification_body(
    event_type: str, project_line: str, actor_name: str | None, task: dict
) -> str:
    summary = f"{task['issue_key']} — {task['title']}"
    if event_type == EVENT_TASK_ASSIGNED:
        headline = (
            f"{actor_name} đã giao công việc cho bạn: {summary}"
            if actor_name
            else f"Bạn được giao công việc: {summary}"
        )
        return "\n".join([headline, project_line, _format_task_meta(task)])
    if event_type == EVENT_TASK_TRANSITIONED:
        headline = (
            f"{actor_name} đã chuyển {summary} sang trạng thái {task['state_name']}"
            if actor_name
            else f"Công việc {summary} đã chuyển sang trạng thái {task['state_name']}"
        )
        return "\n".join([headline, project_line, _format_task_meta(task)])
    due_label = _format_due_date(task["due_date"])
    headline = (
        f"Công việc {summary} sắp đến hạn vào ngày {due_label}"
        if due_label
        else f"Công việc {summary} sắp đến hạn"
    )
    return "\n".join([headline, project_line, _format_task_meta(task, include_due=False)])


def _mention_headline(project: dict, actor_name: str | None, task: dict | None) -> str:
    where = (
        f"tại {task['issue_key']} — {task['title']}"
        if task
        else f"trong dự án {project['name']} ({project['identifier']})"
    )
    if actor_name:
        return f"{actor_name} đã nhắc tên bạn {where}"
    return f"Bạn được nhắc tên trong bình luận {where}"


def _feedback_headline(project: dict, actor_name: str | None, task: dict | None) -> str:
    who = f"Giảng viên {actor_name}" if actor_name else "Giảng viên"
    where = (
        f"cho công việc {task['issue_key']} — {task['title']}"
        if task
        else f"cho dự án {project['name']} ({project['identifier']})"
    )
    return f"{who} đã gửi nhận xét {where}"


def _format_comment_notification_body(
    event_type: str,
    project: dict,
    project_line: str,
    actor_name: str | None,
    task: dict | None,
    comment: dict | None,
) -> str:
    if event_type == EVENT_COMMENT_MENTIONS_ADDED:
        headline = _mention_headline(project, actor_name, task)
        excerpt_label = "Nội dung bình luận"
    else:
        headline = _feedback_headline(project, actor_name, task)
        excerpt_label = "Nội dung nhận xét"
    lines = [headline]
    if task:
        lines.append(project_line)
    if comment and comment["excerpt"]:
        lines.append(f'{excerpt_label}: "{comment["excerpt"]}"')
    return "\n".join(lines)


def _format_notification_body(context: dict) -> str:
    event_type = context["event_type"]
    project = context["project"]
    task = context["task"]
    comment = context["comment"]
    actor_name = context["actor"]["display_name"] if context["actor"] else None
    project_line = f"Dự án: {project['name']} ({project['identifier']})"
    if event_type in COMMENT_EVENT_TYPES:
        return _format_comment_notification_body(
            event_type, project, project_line, actor_name, task, comment
        )
    if task is not None:
        return _format_task_notification_body(event_type, project_line, actor_name, task)
    return project["name"]


def _notification_context(
    *,
    event_type: str,
    project: Project,
    task: Task | None,
    comment: Comment | None,
    actor_uid,
    actor_cache: dict,
) -> dict:
    return {
        "event_type": event_type,
        "project": {
            "id": str(project.pk),
            "identifier": project.identifier,
            "name": project.name[:200],
        },
        "actor": _resolve_actor_summary(actor_uid, actor_cache),
        "task": (
            {
                "id": str(task.pk),
                "issue_key": f"{project.identifier}-{task.sequence_id}",
                "title": task.title[:300],
                "type": task.type,
                "priority": task.priority,
                "priority_label": PRIORITY_LABELS.get(task.priority, task.priority),
                "state_name": task.state.name[:100],
                "state_group": task.state.group,
                "due_date": task.due_date.isoformat() if task.due_date else None,
            }
            if task is not None
            else None
        ),
        "comment": (
            {
                "id": str(comment.pk),
                "excerpt": _clean_excerpt(comment),
                "is_teacher_feedback": comment.is_teacher_feedback,
                "scope": "task" if comment.task_id else "project",
            }
            if comment is not None
            else None
        ),
    }


def valid_id(value):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def current_deadline_revision(task):
    with connection.cursor() as cursor:
        cursor.execute(
            """WITH history AS (
              SELECT stream_sequence, data->'data'->>'due_date' AS due,
                LAG(data->'data'->>'due_date') OVER (ORDER BY stream_sequence) AS previous_due
              FROM core_outbox_events WHERE producer='work-service' AND partition_key=%s
                AND aggregate_type='task' AND aggregate_id=%s
                AND (data->'data') ? 'due_date'
                AND event_type <> 'task.deadline.reminder'
            ) SELECT MAX(stream_sequence) FROM history WHERE due IS DISTINCT FROM previous_due""",
            [str(task.project_id), str(task.pk)],
        )
        return str(cursor.fetchone()[0] or "created")


def _get_active_member_project(user_id, project_id, project_cache: dict) -> Project | None:
    key = (user_id, project_id)
    if key not in project_cache:
        project_cache[key] = Project.objects.filter(
            pk=project_id,
            deleted_at__isnull=True,
            archived_at__isnull=True,
            members__user_id=user_id,
            members__status="ACTIVE",
        ).first()
    return project_cache[key]


def _resolve_comment_target(
    user_id, event_type: str, project: Project, data: dict
) -> tuple[Comment, Task | None] | None:
    comment_id = valid_id(data.get("comment_id") or data.get("id"))
    if comment_id is None:
        return None
    comment = (
        Comment.objects.select_related("task__state")
        .filter(pk=comment_id, deleted_at__isnull=True)
        .first()
    )
    if comment is None or comment.user_id == user_id:
        return None
    task = comment.task
    owner_project_id = task.project_id if task else comment.project_id
    if owner_project_id != project.pk:
        return None
    if (
        event_type == EVENT_COMMENT_MENTIONS_ADDED
        and not comment.mentions.filter(user_id=user_id).exists()
    ):
        return None
    if event_type == EVENT_TEACHER_FEEDBACK_ADDED and not comment.is_teacher_feedback:
        return None
    return comment, task


def _resolve_task_target(user_id, project: Project, data: dict) -> Task | None:
    task_id = valid_id(data.get("task_id") or data.get("id"))
    if task_id is None:
        return None
    task = Task.objects.select_related("state").filter(pk=task_id, project=project).first()
    if task is None or not task.assignments.filter(user_id=user_id).exists():
        return None
    return task


def _is_valid_deadline_reminder(task: Task, data: dict) -> bool:
    day = timezone.localdate(timezone=timezone.get_fixed_timezone(420))
    if task.state.group in {"COMPLETED", "CANCELLED"} or task.due_date is None:
        return False
    if task.due_date > day + timedelta(days=1):
        return False
    return data.get("due_date") == task.due_date.isoformat() and (
        data.get("deadline_revision") == current_deadline_revision(task)
    )


def _notification_target(project: Project, task: Task | None) -> dict:
    if task is not None:
        return {
            "kind": "board-issue",
            "projectId": str(project.pk),
            "issueKey": f"{project.identifier}-{task.sequence_id}",
        }
    return {"kind": "backlog", "projectId": str(project.pk)}


def _resolve_actor_uid(event_type: str, comment: Comment | None, data: dict):
    if comment is not None:
        return comment.user_id
    if event_type == EVENT_TASK_DEADLINE_REMINDER:
        return None
    return valid_id(data.get("actor_user_id"))


def _resolve_notification_subject(
    user_id, event_type: str, project: Project, data: dict
) -> tuple[Comment | None, Task | None] | None:
    if event_type in COMMENT_EVENT_TYPES:
        return _resolve_comment_target(user_id, event_type, project, data)
    task = _resolve_task_target(user_id, project, data)
    if task is None:
        return None
    return None, task


def _is_subject_eligible(event_type: str, task: Task | None, data: dict) -> bool:
    if task is not None and (task.deleted_at or task.archived_at):
        return False
    if event_type == EVENT_TASK_DEADLINE_REMINDER:
        return task is not None and _is_valid_deadline_reminder(task, data)
    if event_type == EVENT_TASK_TRANSITIONED:
        return task is not None and str(data.get("state_id")) == str(task.state_id)
    return True


def resolve_notification(
    user_id, event_type, project_id, data, *, project_cache=None, actor_cache=None
):
    project_cache = project_cache if project_cache is not None else {}
    actor_cache = actor_cache if actor_cache is not None else {}
    project = _get_active_member_project(user_id, project_id, project_cache)
    if project is None or str(data.get("actor_user_id", "")) == str(user_id):
        return DENIED.copy()
    resolved = _resolve_notification_subject(user_id, event_type, project, data)
    if resolved is None:
        return DENIED.copy()
    comment, task = resolved
    if not _is_subject_eligible(event_type, task, data):
        return DENIED.copy()
    context = _notification_context(
        event_type=event_type,
        project=project,
        task=task,
        comment=comment,
        actor_uid=_resolve_actor_uid(event_type, comment, data),
        actor_cache=actor_cache,
    )
    return {
        "eligible": True,
        "title": _format_notification_title(context),
        "body": _format_notification_body(context),
        "target": _notification_target(project, task),
        "context": context,
    }
