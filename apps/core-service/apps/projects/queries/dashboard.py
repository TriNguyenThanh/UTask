from collections import defaultdict
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db import connection
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.projects.metrics import (
    FORMULA_VERSION,
    TERMINAL_GROUPS,
    allocate_points,
    metric_totals_and_groups,
)
from apps.projects.models import ProjectMember
from apps.projects.queries.projects import read_project_scope
from apps.projects.services.locking import lock_project_shared, project_read_snapshot
from apps.tasks.models import Task, TaskAssignment, TaskRelation


def _project_members_map(project):
    return {
        user_id: SimpleNamespace(user_id=user_id, status=status, weekly_capacity=weekly_capacity)
        for user_id, status, weekly_capacity in ProjectMember.objects.filter(
            project=project
        ).values_list("user_id", "status", "weekly_capacity")
    }


def _record_assignee_item(rows, user_id, member, story_points, allocation):
    row = rows.setdefault(
        user_id,
        {
            "user_id": str(user_id),
            "status": member.status if member else None,
            "weekly_capacity": member.weekly_capacity if member else None,
            "assigned_work_item_count": 0,
            "unestimated_work_item_count": 0,
            "allocated_estimate_points": Decimal(0),
        },
    )
    row["assigned_work_item_count"] += 1
    if story_points is None:
        row["unestimated_work_item_count"] += 1
    else:
        row["allocated_estimate_points"] += allocation[user_id]


def _accumulate_assignee_rows(items, members):
    rows = {}
    unassigned_points = 0
    for story_points, users in items:
        if not users and story_points is not None:
            unassigned_points += story_points
        allocation = allocate_points(story_points, users) if story_points is not None else {}
        for user_id in users:
            _record_assignee_item(rows, user_id, members.get(user_id), story_points, allocation)
    return [rows[key] for key in sorted(rows, key=str)], unassigned_points


def _dashboard_assignee_distribution(project, members):
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT
                t.story_points,
                COALESCE(array_agg(ta.user_id) FILTER (WHERE ta.user_id IS NOT NULL), '{}')
            FROM tasks t
            LEFT JOIN task_assignments ta ON ta.task_id = t.id
            WHERE t.project_id = %s
              AND t.deleted_at IS NULL
              AND t.archived_at IS NULL
              AND t.parent_id IS NULL
            GROUP BY t.id, t.story_points
            """,
            [str(project.pk)],
        )
        items = [
            (
                story_points,
                [uid if isinstance(uid, UUID) else UUID(str(uid)) for uid in (raw_users or ())],
            )
            for story_points, raw_users in cursor.fetchall()
        ]
    return _accumulate_assignee_rows(items, members)


def assignee_distribution(project, queryset, *, members=None):
    roots = list(queryset.filter(parent_id__isnull=True).values("id", "story_points"))
    assignments = defaultdict(list)
    root_ids = [r["id"] for r in roots]
    if root_ids:
        for task_id, user_id in TaskAssignment.objects.filter(task_id__in=root_ids).values_list(
            "task_id", "user_id"
        ):
            assignments[task_id].append(user_id)
    if members is None:
        members = _project_members_map(project)
    items = [(item["story_points"], assignments[item["id"]]) for item in roots]
    return _accumulate_assignee_rows(items, members)


def _compute_dashboard_payload(project, members):
    now = timezone.now()
    business_date = now.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    tasks = Task.objects.filter(project=project, deleted_at__isnull=True, archived_at__isnull=True)
    totals, state_distribution = metric_totals_and_groups(tasks, business_date)
    dependency_targets = (
        TaskRelation.objects.filter(
            relation_type="BLOCKS",
            deleted_at__isnull=True,
            task__project=project,
            related_task__project=project,
            task__deleted_at__isnull=True,
            task__archived_at__isnull=True,
        )
        .exclude(task__state__group__in=TERMINAL_GROUPS)
        .values("related_task_id")
    )
    totals["dependency_blocked_task_count"] = (
        tasks.exclude(state__group__in=TERMINAL_GROUPS).filter(pk__in=dependency_targets).count()
    )
    if connection.vendor == "postgresql":
        distribution, unassigned_points = _dashboard_assignee_distribution(project, members)
    else:
        distribution, unassigned_points = assignee_distribution(project, tasks, members=members)
    return {
        "project_id": str(project.pk),
        "formula_version": FORMULA_VERSION,
        "scope": "ACTIVE_TASKS",
        "computed_at": now.isoformat(),
        "business_date": business_date.isoformat(),
        "source_event_sequence": project.event_sequence,
        "board_revision": project.board_revision,
        "totals": totals,
        "state_distribution": state_distribution,
        "assignee_distribution": distribution,
        "unassigned_estimate_points": unassigned_points,
    }


def read_dashboard(actor, project_id):
    with project_read_snapshot():
        project = lock_project_shared(project_id)
        members = _project_members_map(project)
        actor_membership = members.get(actor.id)
        if actor_membership is not None and actor_membership.status == "ACTIVE":
            return _compute_dashboard_payload(project, members)
    _, teacher_proven = read_project_scope(actor, project_id)
    with project_read_snapshot():
        project = lock_project_shared(project_id)
        members = _project_members_map(project)
        actor_membership = members.get(actor.id)
        is_active_member = actor_membership is not None and actor_membership.status == "ACTIVE"
        if not is_active_member and not teacher_proven:
            raise NotFound("Không tìm thấy dự án yêu cầu.")
        return _compute_dashboard_payload(project, members)
