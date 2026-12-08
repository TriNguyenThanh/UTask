import json
from collections import defaultdict
from uuid import UUID

from django.apps import apps
from django.contrib.postgres.aggregates import JSONBAgg
from django.core import signing
from django.db import connection
from django.db.models import (
    BooleanField,
    Count,
    Exists,
    F,
    IntegerField,
    JSONField,
    OuterRef,
    Q,
    Subquery,
    TextField,
    Value,
    Window,
)
from django.db.models.functions import Cast, Coalesce, JSONObject, RowNumber
from rest_framework.exceptions import NotFound

from apps.accounts.interface import get_user_profiles
from apps.messaging.services.receipts import payload_hash
from apps.projects.filters import BoardTaskFilter
from apps.projects.models import State
from apps.projects.queries.projects import extract_profile, readable_project
from apps.tasks.models import Task, TaskAssignment, TaskLabel
from common.errors import CoreAPIError

FILTER_FIELDS = (
    "sprint_id",
    "assignee_id",
    "priority",
    "is_blocked",
    "epic_id",
    "label_id",
    "type",
    "search",
    "include_subtasks",
)
CARD_ONLY_FIELDS = (
    "id",
    "state_id",
    "sequence_id",
    "title",
    "type",
    "priority",
    "story_points",
    "due_date",
    "is_blocked",
    "blocked_reason",
    "epic_id",
    "parent_id",
    "sort_order",
    "version",
)


def filtered_tasks(project, params):
    queryset = Task.objects.filter(
        project=project,
        deleted_at__isnull=True,
        archived_at__isnull=True,
        state__project=project,
        state__deleted_at__isnull=True,
    )
    if not params.get("include_subtasks", False) and params.get("type") != Task.Type.SUBTASK:
        queryset = queryset.filter(parent_id__isnull=True)
    filters = {key: params[key] for key in FILTER_FIELDS if key in params}
    if not filters:
        return queryset
    filterset = BoardTaskFilter(filters, queryset=queryset)
    if not filterset.is_valid():
        raise CoreAPIError("VALIDATION_ERROR", "Bộ lọc bảng công việc không hợp lệ.")
    return filterset.qs


def _annotate_card_metrics(queryset):
    subtask_count = (
        Task.objects.filter(parent_id=OuterRef("pk"), deleted_at__isnull=True)
        .order_by()
        .values("parent_id")
        .annotate(n=Count("pk"))
        .values("n")
    )
    assignees_subquery = (
        TaskAssignment.objects.filter(task_id=OuterRef("pk"))
        .order_by()
        .values("task_id")
        .annotate(
            items=JSONBAgg(
                Cast(F("user_id"), TextField()),
                order_by=("assigned_at", "id"),
            )
        )
        .values("items")
    )
    labels_subquery = (
        TaskLabel.objects.filter(task_id=OuterRef("pk"), label__deleted_at__isnull=True)
        .order_by()
        .values("task_id")
        .annotate(
            items=JSONBAgg(
                JSONObject(
                    id=Cast(F("label_id"), TextField()),
                    name=F("label__name"),
                    color=F("label__color"),
                ),
                order_by=("label__name", "label_id"),
            )
        )
        .values("items")
    )
    annotations = {
        "subtasks_count": Coalesce(Subquery(subtask_count, output_field=IntegerField()), Value(0)),
        "card_assignee_ids": Coalesce(
            Subquery(assignees_subquery, output_field=JSONField()),
            Value([], output_field=JSONField()),
        ),
        "card_labels": Coalesce(
            Subquery(labels_subquery, output_field=JSONField()),
            Value([], output_field=JSONField()),
        ),
    }
    if apps.is_installed("apps.collaboration"):
        comment_count = (
            apps.get_model("collaboration", "Comment")
            .objects.filter(task_id=OuterRef("pk"), deleted_at__isnull=True)
            .order_by()
            .values("task_id")
            .annotate(n=Count("pk"))
            .values("n")
        )
        attachment_count = (
            apps.get_model("collaboration", "Attachment")
            .objects.filter(task_id=OuterRef("pk"), status="CONFIRMED", deleted_at__isnull=True)
            .order_by()
            .values("task_id")
            .annotate(n=Count("pk"))
            .values("n")
        )
        annotations["comments_count"] = Coalesce(
            Subquery(comment_count, output_field=IntegerField()), Value(0)
        )
        annotations["attachments_count"] = Coalesce(
            Subquery(attachment_count, output_field=IntegerField()), Value(0)
        )
    else:
        annotations["comments_count"] = Value(0, output_field=IntegerField())
        annotations["attachments_count"] = Value(0, output_field=IntegerField())
    if apps.is_installed("apps.integrations"):
        pr_links = apps.get_model("integrations", "TaskGitHubLink").objects.filter(
            task_id=OuterRef("pk"),
            link_type="PULL_REQUEST",
            confirmation_status="CONFIRMED",
            deleted_at__isnull=True,
        )
        annotations["has_pull_request"] = Exists(pr_links)
    else:
        annotations["has_pull_request"] = Value(False, output_field=BooleanField())
    return queryset.annotate(**annotations)


def _hydrate_card_metrics(tasks):
    if not tasks:
        return
    if apps.is_installed("apps.collaboration"):
        comments_expr = (
            "(SELECT COUNT(*) FROM comments c WHERE c.task_id = t.id AND c.deleted_at IS NULL)"
        )
        attachments_expr = (
            "(SELECT COUNT(*) FROM attachments a"
            " WHERE a.task_id = t.id AND a.status = 'CONFIRMED' AND a.deleted_at IS NULL)"
        )
    else:
        comments_expr = "0"
        attachments_expr = "0"
    if apps.is_installed("apps.integrations"):
        pr_expr = (
            "EXISTS(SELECT 1 FROM task_github_links tgl"
            " WHERE tgl.task_id = t.id AND tgl.link_type = 'PULL_REQUEST'"
            " AND tgl.confirmation_status = 'CONFIRMED' AND tgl.deleted_at IS NULL)"
        )
    else:
        pr_expr = "FALSE"
    sql = f"""
        SELECT
            t.id,
            (SELECT COUNT(*) FROM tasks st WHERE st.parent_id = t.id AND st.deleted_at IS NULL),
            COALESCE((
                SELECT jsonb_agg(ta.user_id::text ORDER BY ta.assigned_at, ta.id)
                FROM task_assignments ta
                WHERE ta.task_id = t.id
            ), '[]'::jsonb),
            COALESCE((
                SELECT jsonb_agg(
                    jsonb_build_object('id', tl.label_id::text, 'name', l.name, 'color', l.color)
                    ORDER BY l.name, tl.label_id
                )
                FROM task_labels tl
                JOIN labels l ON l.id = tl.label_id
                WHERE tl.task_id = t.id AND l.deleted_at IS NULL
            ), '[]'::jsonb),
            {comments_expr},
            {attachments_expr},
            {pr_expr}
        FROM unnest(%s::uuid[]) AS t(id)
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [[str(task.pk) for task in tasks]])
        metrics_by_id = {
            (row[0] if isinstance(row[0], UUID) else UUID(str(row[0]))): row[1:]
            for row in cursor.fetchall()
        }
    for task in tasks:
        row = metrics_by_id.get(task.pk)
        if row is None:
            task.subtasks_count = 0
            task.card_assignee_ids = []
            task.card_labels = []
            task.comments_count = 0
            task.attachments_count = 0
            task.has_pull_request = False
            continue
        subtasks_count, raw_assignees, raw_labels, comments_count, attachments_count, has_pr = row
        task.subtasks_count = subtasks_count or 0
        task.card_assignee_ids = (
            json.loads(raw_assignees) if isinstance(raw_assignees, str) else (raw_assignees or [])
        )
        task.card_labels = (
            json.loads(raw_labels) if isinstance(raw_labels, str) else (raw_labels or [])
        )
        task.comments_count = comments_count or 0
        task.attachments_count = attachments_count or 0
        task.has_pull_request = bool(has_pr)


def _hydrate_card_assignees(tasks):
    user_ids = {UUID(uid) for task in tasks for uid in getattr(task, "card_assignee_ids", ()) or ()}
    profiles = get_user_profiles(user_ids) if user_ids else {}
    for task in tasks:
        assignees = []
        for raw_uid in getattr(task, "card_assignee_ids", ()) or ():
            uid = UUID(raw_uid)
            display_name, avatar_url = extract_profile(profiles, uid)
            assignees.append(
                {
                    "user_id": str(uid),
                    "display_name": display_name,
                    "avatar_url": avatar_url,
                }
            )
        task.card_assignees = assignees


def cursor_scope(project, actor, state_id, params):
    return {
        "v": 1,
        "project_id": str(project.pk),
        "state_id": str(state_id),
        "actor_id": str(actor.id),
        "revision": project.board_revision,
        "filter_hash": payload_hash({key: params[key] for key in FILTER_FIELDS if key in params}),
    }


def encode_cursor(scope, task):
    return signing.dumps(
        {**scope, "rank": task.sort_order, "task_id": str(task.pk)},
        salt="work-board-v1",
        compress=True,
    )


def decode_cursor(token, expected_scope):
    try:
        cut = signing.loads(token, salt="work-board-v1", max_age=86400)
        for field in ("v", "project_id", "state_id", "actor_id", "filter_hash"):
            if cut[field] != expected_scope[field]:
                raise ValueError()
        UUID(cut["task_id"])
        if not isinstance(cut["rank"], (int, float)):
            raise ValueError()
    except (signing.BadSignature, KeyError, TypeError, ValueError) as exc:
        raise CoreAPIError(
            "VALIDATION_ERROR",
            "Vị trí phân trang không khớp với bảng công việc hoặc bộ lọc hiện tại.",
        ) from exc
    if cut["revision"] != expected_scope["revision"]:
        raise CoreAPIError(
            "BOARD_REVISION_CHANGED",
            "Bảng công việc đã có thay đổi, vui lòng tải lại danh sách cột trạng thái.",
            409,
        )
    return cut


def card(task, identifier, *, assignees=None, labels=None):
    resolved_assignees = assignees if assignees is not None else getattr(task, "card_assignees", ())
    resolved_labels = labels if labels is not None else getattr(task, "card_labels", ())
    return {
        "id": str(task.pk),
        "code": f"{identifier}-{task.sequence_id}",
        "title": task.title,
        "type": task.type,
        "priority": task.priority,
        "story_points": task.story_points,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "is_blocked": task.is_blocked,
        "blocked_reason": task.blocked_reason,
        "epic_id": str(task.epic_id) if task.epic_id else None,
        "parent_id": str(task.parent_id) if task.parent_id else None,
        "sort_order": task.sort_order,
        "version": task.version,
        "assignees": list(resolved_assignees),
        "labels": list(resolved_labels),
        "subtasks_count": getattr(task, "subtasks_count", 0),
        "comments_count": getattr(task, "comments_count", 0),
        "attachments_count": getattr(task, "attachments_count", 0),
        "has_pull_request": bool(getattr(task, "has_pull_request", False)),
    }


def column_page(state, rows, total, project, actor, params, size):
    has_more = len(rows) > size
    page = rows[:size]
    return {
        "state_id": str(state.pk),
        "state_name": state.name,
        "state_group": state.group,
        "sequence": state.sequence,
        "column_total_tasks": total,
        "has_more": has_more,
        "next_cursor": encode_cursor(cursor_scope(project, actor, state.pk, params), page[-1])
        if has_more
        else None,
        "tasks": [card(task, project.identifier) for task in page],
    }


def read_board(actor, project_id, params, *, state_id=None):
    with readable_project(actor, project_id) as project:
        base_queryset = filtered_tasks(project, params)
        # Card/cursor/grouping need card columns only (never description_html/acceptance_criteria).
        use_pg_hydrate = connection.vendor == "postgresql"
        card_base = base_queryset.only(*CARD_ONLY_FIELDS)
        card_queryset = card_base if use_pg_hydrate else _annotate_card_metrics(card_base)
        if state_id is not None:
            state = State.objects.filter(
                project=project, pk=state_id, deleted_at__isnull=True
            ).first()
            if state is None:
                raise NotFound("Không tìm thấy cột trạng thái yêu cầu.")
            page_queryset = card_queryset.filter(state=state)
            size = params["page_size"]
            cursor = params.get("cursor")
            if cursor:
                cut = decode_cursor(cursor, cursor_scope(project, actor, state.pk, params))
                page_queryset = page_queryset.filter(
                    Q(sort_order__gt=cut["rank"]) | Q(sort_order=cut["rank"], id__gt=cut["task_id"])
                )
            rows = list(page_queryset.order_by("sort_order", "id")[: size + 1])
            total = (
                base_queryset.filter(state=state).count()
                if (cursor or len(rows) > size)
                else len(rows)
            )
            page = rows[:size]
            if use_pg_hydrate:
                _hydrate_card_metrics(page)
            _hydrate_card_assignees(page)
            return {
                "project_id": str(project.pk),
                "board_revision": project.board_revision,
                **column_page(state, rows, total, project, actor, params, size),
            }
        if params.get("cursor"):
            raise CoreAPIError(
                "VALIDATION_ERROR",
                "Vui lòng sử dụng tính năng tải theo từng cột trạng thái để phân trang.",
            )
        size = params["limit_per_column"]
        states = list(project.states.filter(deleted_at__isnull=True).order_by("sequence", "id"))
        counts = dict(
            base_queryset.values("state_id")
            .annotate(total=Count("id"))
            .values_list("state_id", "total")
        )
        total_tasks = sum(counts.values())
        grouped = defaultdict(list)
        if total_tasks > 0:
            if max(counts.values()) <= size:
                rows = card_queryset.order_by("state_id", "sort_order", "id")
            else:
                rows = (
                    card_queryset.annotate(
                        _column_row=Window(
                            expression=RowNumber(),
                            partition_by=[F("state_id")],
                            order_by=[F("sort_order").asc(), F("id").asc()],
                        )
                    )
                    .filter(_column_row__lte=size + 1)
                    .order_by("state_id", "sort_order", "id")
                )
            for task in rows:
                grouped[task.state_id].append(task)
            visible_cards = [task for state in states for task in grouped[state.pk][:size]]
            if use_pg_hydrate:
                _hydrate_card_metrics(visible_cards)
            _hydrate_card_assignees(visible_cards)
        return {
            "project_id": str(project.pk),
            "board_revision": project.board_revision,
            "columns": [
                column_page(
                    state, grouped[state.pk], counts.get(state.pk, 0), project, actor, params, size
                )
                for state in states
            ],
            "total_columns": len(states),
            "total_tasks": total_tasks,
        }
