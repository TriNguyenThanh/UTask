"""Atomic execution and durable receipts for verified AI chat plans."""

import heapq
from datetime import date
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.activities.services import record_work_activity as record_activity
from apps.collaboration.services.comments import comment_command
from apps.messaging.services.receipts import (
    bind_ai_receipt,
    claim_receipt,
    finish_receipt,
    lookup_ai_receipt,
    lookup_receipt,
    replay_response,
)
from apps.projects.models import State
from apps.projects.permissions import active_member, is_project_classroom_writable
from apps.projects.queries.projects import visible_project
from apps.projects.services.locking import lock_project
from apps.sprints.models import Sprint, SprintTask
from apps.sprints.services.closure import close_sprint_locked
from apps.sprints.services.lifecycle import (
    create_sprint_locked,
    start_sprint_locked,
    update_sprint_locked,
)
from apps.sprints.services.scope import change_scope_locked
from apps.tasks.models import Task, TaskAssignment
from apps.tasks.permissions import require_member_fields, require_task_writer
from apps.tasks.services.creation import create_tasks_locked, validate_links
from apps.tasks.services.mutations import persist_task
from apps.tasks.services.notification_events import emit_assignment
from common.content import clean_content
from common.errors import CoreAPIError
from infrastructure.ai import ai_chat_client

MEMBER_UPDATE_TASK_FIELDS = frozenset(
    {"title", "description_html", "acceptance_criteria", "state_id"}
)
VALID_TASK_TYPES = frozenset({"TASK", "BUG", "STORY", "SUBTASK"})
VALID_PRIORITIES = frozenset({"LOW", "MEDIUM", "HIGH", "URGENT"})
_ARCHIVED_PROJECT_READONLY_MESSAGE = "Dự án đã được lưu trữ nên chỉ cho phép đọc."


def _plan_item_key(project_id):
    return f"plan:{project_id}"


def _parse_date_value(value, field_name):
    if value is None:
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise CoreAPIError(
                "VALIDATION_ERROR",
                f"Giá trị ngày cho trường {field_name} không hợp lệ.",
                status_code=422,
            ) from exc
    raise CoreAPIError(
        "VALIDATION_ERROR",
        f"Giá trị ngày cho trường {field_name} không hợp lệ.",
        status_code=422,
    )


def _has_field(fields, key, snapshot_after, *, nullable):
    if key not in fields:
        return False
    value = fields[key]
    if value is not None:
        return True
    if not nullable:
        return False
    if snapshot_after is not None:
        return key in snapshot_after
    return True


def _local_ref_dependencies(action):
    deps = list(action.get("depends_on") or [])
    fields = action.get("fields")
    if isinstance(fields, dict):
        for ref_key in ("parent", "sprint"):
            ref = fields.get(ref_key)
            if isinstance(ref, dict) and "action_id" in ref:
                deps.append(ref["action_id"])
    for ref_key in ("target", "target_sprint"):
        ref = action.get(ref_key)
        if isinstance(ref, dict) and "action_id" in ref:
            deps.append(ref["action_id"])
    return deps


def _ordered_actions(actions):
    by_id = {}
    index_of = {}
    for index, action in enumerate(actions):
        action_id = action["action_id"]
        by_id[action_id] = action
        index_of[action_id] = index

    in_degree = {action["action_id"]: 0 for action in actions}
    dependents = {action["action_id"]: [] for action in actions}
    for action in actions:
        aid = action["action_id"]
        for dep in dict.fromkeys(_local_ref_dependencies(action)):
            if dep not in by_id:
                raise CoreAPIError(
                    "VALIDATION_ERROR",
                    "Kế hoạch chứa tham chiếu hành động không tồn tại.",
                    status_code=422,
                )
            dependents[dep].append(aid)
            in_degree[aid] += 1

    heap = [index_of[aid] for aid, deg in in_degree.items() if deg == 0]
    heapq.heapify(heap)
    ordered = []
    while heap:
        idx = heapq.heappop(heap)
        action = actions[idx]
        ordered.append(action)
        for dep_id in dependents[action["action_id"]]:
            in_degree[dep_id] -= 1
            if in_degree[dep_id] == 0:
                heapq.heappush(heap, index_of[dep_id])

    if len(ordered) != len(actions):
        raise CoreAPIError(
            "VALIDATION_ERROR",
            "Kế hoạch chứa phụ thuộc vòng lặp không thể thực thi.",
            status_code=422,
        )
    return ordered


def _collect_target_refs(plan, project_id):
    task_targets = {}
    sprint_targets = {}
    source_task_versions = {}
    source_sprint_versions = {}
    source_project_version = None

    for source in plan.source_versions:
        domain = source["domain"]
        src_id = UUID(str(source["id"]))
        src_ver = source["version"]
        if domain == "project":
            if src_id != project_id:
                raise CoreAPIError(
                    "PLAN_MISMATCH",
                    "Kế hoạch không thuộc dự án được chọn.",
                    status_code=409,
                )
            source_project_version = src_ver
        elif domain == "task":
            source_task_versions[src_id] = src_ver
        elif domain == "sprint":
            source_sprint_versions[src_id] = src_ver

    for action in plan.actions:
        for container in (action, action.get("fields") or {}):
            if not isinstance(container, dict):
                continue
            for key in ("target", "parent", "sprint", "target_sprint"):
                ref = container.get(key)
                if not isinstance(ref, dict):
                    continue
                if "task_id" in ref:
                    tid = UUID(str(ref["task_id"]))
                    ver = ref.get("version")
                    if tid in task_targets and ver is not None and task_targets[tid] != ver:
                        raise CoreAPIError(
                            "PLAN_MISMATCH",
                            "Phiên bản công việc trong kế hoạch không đồng nhất.",
                            status_code=409,
                        )
                    if ver is not None:
                        task_targets[tid] = ver
                    else:
                        task_targets.setdefault(tid, None)
                elif "sprint_id" in ref:
                    sid = UUID(str(ref["sprint_id"]))
                    ver = ref.get("version")
                    if sid in sprint_targets and ver is not None and sprint_targets[sid] != ver:
                        raise CoreAPIError(
                            "PLAN_MISMATCH",
                            "Phiên bản chu kỳ làm việc trong kế hoạch không đồng nhất.",
                            status_code=409,
                        )
                    if ver is not None:
                        sprint_targets[sid] = ver
                    else:
                        sprint_targets.setdefault(sid, None)
                elif "project_id" in ref and UUID(str(ref["project_id"])) != project_id:
                    raise CoreAPIError(
                        "PLAN_MISMATCH",
                        "Mục tiêu bình luận không khớp với dự án hiện tại.",
                        status_code=409,
                    )
    return (
        source_project_version,
        source_task_versions,
        source_sprint_versions,
        task_targets,
        sprint_targets,
    )


def _conflict_version():
    return CoreAPIError(
        "VERSION_CONFLICT",
        "Dữ liệu dự án đã thay đổi so với lúc lập kế hoạch. Vui lòng làm mới và tạo lại đề xuất.",
        status_code=409,
    )


def _lock_and_verify_targets(project, actor, member, plan):
    (
        source_project_version,
        source_task_versions,
        source_sprint_versions,
        task_targets,
        sprint_targets,
    ) = _collect_target_refs(plan, project.pk)

    if source_project_version is not None and project.version != source_project_version:
        raise _conflict_version()

    all_task_ids = sorted(set(source_task_versions) | set(task_targets))
    all_sprint_ids = sorted(set(source_sprint_versions) | set(sprint_targets))

    list(State.objects.select_for_update().filter(project=project).order_by("id"))

    locked_tasks = {}
    if all_task_ids:
        raw_tasks = list(
            Task.objects.select_for_update()
            .select_related("state")
            .filter(pk__in=all_task_ids)
            .order_by("id")
        )
        for task in raw_tasks:
            if task.project_id != project.pk:
                raise CoreAPIError(
                    "INSUFFICIENT_PERMISSION",
                    "Kế hoạch tham chiếu công việc không thuộc dự án này.",
                    status_code=403,
                )
            if task.deleted_at is not None or task.archived_at is not None:
                raise _conflict_version()
            locked_tasks[task.pk] = task
        if len(locked_tasks) != len(all_task_ids):
            raise _conflict_version()
        list(
            SprintTask.objects.select_for_update()
            .filter(task_id__in=all_task_ids, ended_at__isnull=True, deleted_at__isnull=True)
            .order_by("id")
        )

    locked_sprints = {}
    if all_sprint_ids:
        raw_sprints = list(
            Sprint.objects.select_for_update().filter(pk__in=all_sprint_ids).order_by("id")
        )
        for sprint in raw_sprints:
            if sprint.project_id != project.pk:
                raise CoreAPIError(
                    "INSUFFICIENT_PERMISSION",
                    "Kế hoạch tham chiếu chu kỳ làm việc không thuộc dự án này.",
                    status_code=403,
                )
            if sprint.archived_at is not None:
                raise _conflict_version()
            locked_sprints[sprint.pk] = sprint
        if len(locked_sprints) != len(all_sprint_ids):
            raise _conflict_version()

    for tid, expected_ver in source_task_versions.items():
        if locked_tasks[tid].version != expected_ver:
            raise _conflict_version()
    for tid, expected_ver in task_targets.items():
        if expected_ver is not None and locked_tasks[tid].version != expected_ver:
            raise _conflict_version()
    for sid, expected_ver in source_sprint_versions.items():
        if locked_sprints[sid].version != expected_ver:
            raise _conflict_version()
    for sid, expected_ver in sprint_targets.items():
        if expected_ver is not None and locked_sprints[sid].version != expected_ver:
            raise _conflict_version()

    assigned_task_ids = set()
    if member.role != "LEADER" and all_task_ids:
        assigned_task_ids = set(
            TaskAssignment.objects.filter(task_id__in=all_task_ids, user_id=actor.id).values_list(
                "task_id", flat=True
            )
        )

    for action in plan.actions:
        if member.role == "LEADER":
            continue
        action_type = action["type"]
        if action_type == "add_comment":
            continue
        if action_type == "update_task":
            raw_task_id = (action.get("target") or {}).get("task_id")
            if not raw_task_id:
                raise CoreAPIError(
                    "VALIDATION_ERROR",
                    "Thao tác cập nhật công việc phải tham chiếu công việc hợp lệ.",
                    status_code=422,
                )
            target_tid = UUID(str(raw_task_id))
            if target_tid not in assigned_task_ids:
                raise CoreAPIError(
                    "PERMISSION_DENIED",
                    "Thành viên chỉ có quyền chỉnh sửa công việc được giao cho mình.",
                    status_code=403,
                )
            fields = action.get("fields") or {}
            snapshot_after = plan.snapshot_after(action["action_id"])
            changed_keys = set()
            for key, nullable in (
                ("title", False),
                ("description_html", False),
                ("acceptance_criteria", False),
                ("priority", False),
                ("story_points", True),
                ("due_date", True),
                ("state_id", False),
                ("assignee_ids", False),
                ("sprint", True),
            ):
                if _has_field(fields, key, snapshot_after, nullable=nullable):
                    changed_keys.add(key)
            reason = fields.get("scope_change_reason")
            if isinstance(reason, str) and reason.strip():
                changed_keys.add("scope_change_reason")
            require_member_fields(
                member, {key: True for key in changed_keys}, MEMBER_UPDATE_TASK_FIELDS
            )
            continue
        raise CoreAPIError(
            "LEADER_PERMISSION_REQUIRED",
            "Chỉ trưởng nhóm mới có quyền thực hiện thao tác quản lý này.",
            status_code=403,
        )


def _resolve_task_ref(ref, created_tasks, project):
    if ref is None:
        return None
    if "action_id" in ref:
        aid = ref["action_id"]
        if aid not in created_tasks:
            raise CoreAPIError(
                "VALIDATION_ERROR",
                "Tham chiếu công việc nội bộ trong kế hoạch không hợp lệ.",
                status_code=422,
            )
        return (
            Task.objects.select_for_update()
            .select_related("state")
            .get(
                pk=created_tasks[aid].pk,
                project=project,
                deleted_at__isnull=True,
                archived_at__isnull=True,
            )
        )
    tid = UUID(str(ref["task_id"]))
    task = (
        Task.objects.select_for_update()
        .select_related("state")
        .filter(pk=tid, project=project, deleted_at__isnull=True, archived_at__isnull=True)
        .first()
    )
    if task is None:
        raise _conflict_version()
    return task


def _resolve_sprint_ref(ref, created_sprints, project):
    if ref is None:
        return None
    if "action_id" in ref:
        aid = ref["action_id"]
        if aid not in created_sprints:
            raise CoreAPIError(
                "VALIDATION_ERROR",
                "Tham chiếu chu kỳ làm việc nội bộ trong kế hoạch không hợp lệ.",
                status_code=422,
            )
        return Sprint.objects.select_for_update().get(
            pk=created_sprints[aid].pk, project=project, archived_at__isnull=True
        )
    sid = UUID(str(ref["sprint_id"]))
    sprint = (
        Sprint.objects.select_for_update()
        .filter(pk=sid, project=project, archived_at__isnull=True)
        .first()
    )
    if sprint is None:
        raise _conflict_version()
    return sprint


def _default_state_id(project):
    state_id = (
        State.objects.filter(project=project, is_default=True).values_list("id", flat=True).first()
    )
    if state_id is not None:
        return state_id
    state_id = (
        State.objects.filter(project=project)
        .order_by("position", "id")
        .values_list("id", flat=True)
        .first()
    )
    if state_id is None:
        raise CoreAPIError(
            "INVALID_WORKFLOW_STATE",
            "Dự án chưa có trạng thái quy trình mặc định để tạo công việc.",
            status_code=422,
        )
    return state_id


def _apply_create_task(project, actor, plan, action, created_tasks, created_sprints):
    fields = action["fields"]
    title = str(fields.get("title") or "").strip()
    if not title or len(title) > 300:
        raise CoreAPIError("VALIDATION_ERROR", "Tiêu đề công việc không hợp lệ.", status_code=422)
    task_type = fields.get("type", "TASK")
    if task_type not in VALID_TASK_TYPES:
        raise CoreAPIError("VALIDATION_ERROR", "Loại công việc không hợp lệ.", status_code=422)
    priority = fields.get("priority", "MEDIUM")
    if priority not in VALID_PRIORITIES:
        raise CoreAPIError("VALIDATION_ERROR", "Mức độ ưu tiên không hợp lệ.", status_code=422)
    parent_task = _resolve_task_ref(fields.get("parent"), created_tasks, project)
    if task_type == "SUBTASK" and parent_task is None:
        raise CoreAPIError(
            "VALIDATION_ERROR",
            "Công việc con bắt buộc phải gắn với một công việc cha.",
            status_code=422,
        )
    if parent_task is not None and parent_task.type == "SUBTASK":
        raise CoreAPIError(
            "VALIDATION_ERROR",
            "Không thể tạo công việc con trực thuộc một công việc con khác.",
            status_code=422,
        )
    if task_type != "SUBTASK" and parent_task is not None:
        raise CoreAPIError(
            "VALIDATION_ERROR",
            "Chỉ công việc con mới được gắn với công việc cha.",
            status_code=422,
        )

    raw_state_id = fields.get("state_id")
    state_id = UUID(str(raw_state_id)) if raw_state_id else _default_state_id(project)
    raw_ac = fields.get("acceptance_criteria") or ""
    clean_ac, _, _ = clean_content(raw_ac) if raw_ac else ("", "", set())

    item = {
        "title": title,
        "description_html": fields.get("description_html") or "",
        "acceptance_criteria": clean_ac,
        "type": task_type,
        "priority": priority,
        "story_points": fields.get("story_points"),
        "due_date": _parse_date_value(fields.get("due_date"), "due_date"),
        "state_id": state_id,
        "assignee_ids": [UUID(str(uid)) for uid in (fields.get("assignee_ids") or [])],
        "parent_id": parent_task.pk if parent_task is not None else None,
        "ai_proposal_id": str(plan.plan_id),
        "ai_local_id": action["action_id"],
        "ai_revision": str(plan.version),
        "ai_payload_hash": plan.digest,
    }
    task_source = "AI_DECOMPOSED" if task_type == "SUBTASK" else "AI_BACKLOG"
    [task] = create_tasks_locked(project, actor, [item], source=task_source)
    created_tasks[action["action_id"]] = task

    if fields.get("sprint") is not None:
        target_sprint = _resolve_sprint_ref(fields["sprint"], created_sprints, project)
        change_scope_locked(
            project,
            target_sprint,
            actor,
            {
                "action": "ADD",
                "task_ids": [task.pk],
                "scope_change_reason": fields.get("scope_change_reason") or "",
            },
        )
    return {
        "action_id": action["action_id"],
        "type": "create_task",
        "resource_type": "task",
        "resource_id": str(task.pk),
        "version": task.version,
        "task_code": f"{project.identifier}-{task.sequence_id}",
        "title": task.title,
    }


def _apply_update_task(project, actor, plan, action, created_sprints):
    task = _resolve_task_ref(action["target"], {}, project)
    require_task_writer(project, actor, task)
    fields = action.get("fields") or {}
    snapshot_after = plan.snapshot_after(action["action_id"])

    changes = {}
    state_changes = {}
    newly_assigned = set()
    junction_changed = False

    if _has_field(fields, "title", snapshot_after, nullable=False):
        title = str(fields["title"]).strip()
        if not title or len(title) > 300:
            raise CoreAPIError(
                "VALIDATION_ERROR", "Tiêu đề công việc không hợp lệ.", status_code=422
            )
        changes["title"] = title
    if _has_field(fields, "description_html", snapshot_after, nullable=False):
        html, text, _ = clean_content(fields["description_html"] or "")
        changes["description_html"] = html
        changes["description_stripped"] = text
    if _has_field(fields, "acceptance_criteria", snapshot_after, nullable=False):
        html, _, _ = clean_content(fields["acceptance_criteria"] or "")
        changes["acceptance_criteria"] = html
    if _has_field(fields, "priority", snapshot_after, nullable=False):
        priority = fields["priority"]
        if priority not in VALID_PRIORITIES:
            raise CoreAPIError("VALIDATION_ERROR", "Mức độ ưu tiên không hợp lệ.", status_code=422)
        changes["priority"] = priority
    if _has_field(fields, "story_points", snapshot_after, nullable=True):
        points = fields["story_points"]
        if points is not None and (type(points) is not int or points < 0 or points > 2147483647):
            raise CoreAPIError("VALIDATION_ERROR", "Điểm ước lượng không hợp lệ.", status_code=422)
        changes["story_points"] = points
    if _has_field(fields, "due_date", snapshot_after, nullable=True):
        changes["due_date"] = _parse_date_value(fields["due_date"], "due_date")

    if _has_field(fields, "state_id", snapshot_after, nullable=False):
        target_state_id = UUID(str(fields["state_id"]))
        new_state = (
            State.objects.select_for_update()
            .filter(project=project, pk=target_state_id, deleted_at__isnull=True)
            .first()
        )
        if new_state is None:
            raise CoreAPIError(
                "INVALID_WORKFLOW_STATE",
                "Trạng thái quy trình không thuộc dự án này.",
                status_code=422,
            )
        if new_state.pk != task.state_id:
            state_changes["state_id"] = new_state.pk
            if new_state.group == "COMPLETED" and task.completed_at is None:
                state_changes["completed_at"] = timezone.now()
            elif new_state.group != "COMPLETED" and task.completed_at is not None:
                state_changes["completed_at"] = None

    if _has_field(fields, "assignee_ids", snapshot_after, nullable=False):
        raw_assignees = [UUID(str(uid)) for uid in fields["assignee_ids"]]
        _, assignees, _ = validate_links(
            project,
            {
                "state_id": state_changes.get("state_id", task.state_id),
                "assignee_ids": raw_assignees,
                "label_ids": [],
                "epic_id": None,
            },
        )
        current = set(task.assignments.values_list("user_id", flat=True))
        if assignees != current:
            newly_assigned = assignees - current
            task.assignments.filter(user_id__in=current - assignees).delete()
            TaskAssignment.objects.bulk_create(
                [TaskAssignment(task=task, user_id=uid) for uid in sorted(assignees - current)]
            )
            record_activity(
                task,
                actor.id,
                "updated",
                field="assignee_ids",
                old=sorted(current),
                new=sorted(assignees),
            )
            junction_changed = True

    if junction_changed:
        changes["updated_at"] = timezone.now()
    if changes:
        persist_task(project, actor, task, changes)
    if state_changes:
        persist_task(
            project,
            actor,
            task,
            state_changes,
            event_type="task.transitioned",
            verb="transitioned",
        )
    if newly_assigned:
        emit_assignment(project, task, actor.id, newly_assigned)

    if _has_field(fields, "sprint", snapshot_after, nullable=True):
        reason = fields.get("scope_change_reason") or ""
        membership = (
            SprintTask.objects.select_for_update()
            .select_related("sprint")
            .filter(task=task, ended_at__isnull=True, deleted_at__isnull=True)
            .first()
        )
        if fields["sprint"] is None:
            if membership is not None:
                change_scope_locked(
                    project,
                    membership.sprint,
                    actor,
                    {"action": "REMOVE", "task_ids": [task.pk], "scope_change_reason": reason},
                )
        else:
            target_sprint = _resolve_sprint_ref(fields["sprint"], created_sprints, project)
            change_scope_locked(
                project,
                target_sprint,
                actor,
                {"action": "ADD", "task_ids": [task.pk], "scope_change_reason": reason},
            )

    task.refresh_from_db(fields=["version", "title"])
    return {
        "action_id": action["action_id"],
        "type": "update_task",
        "resource_type": "task",
        "resource_id": str(task.pk),
        "version": task.version,
        "task_code": f"{project.identifier}-{task.sequence_id}",
        "title": task.title,
    }


def _apply_create_sprint(project, actor, action, created_sprints):
    fields = action["fields"]
    name = str(fields.get("name") or "").strip()
    if not name or len(name) > 200:
        raise CoreAPIError("VALIDATION_ERROR", "Tên chu kỳ làm việc không hợp lệ.", status_code=422)
    start_date = _parse_date_value(fields.get("start_date"), "start_date")
    end_date = _parse_date_value(fields.get("end_date"), "end_date")
    if start_date and end_date and start_date > end_date:
        raise CoreAPIError(
            "VALIDATION_ERROR",
            "Khoảng thời gian kế hoạch của chu kỳ làm việc không hợp lệ.",
            status_code=422,
        )
    sprint = create_sprint_locked(
        project,
        actor,
        {
            "name": name,
            "goal": fields.get("goal") or "",
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    created_sprints[action["action_id"]] = sprint
    return {
        "action_id": action["action_id"],
        "type": "create_sprint",
        "resource_type": "sprint",
        "resource_id": str(sprint.pk),
        "version": sprint.version,
        "task_code": None,
        "title": sprint.name,
    }


def _apply_update_sprint(project, actor, plan, action):
    sprint = _resolve_sprint_ref(action["target"], {}, project)
    if sprint.status == "COMPLETED":
        raise CoreAPIError("INVALID_OPERATION", "Không thể chỉnh sửa chu kỳ làm việc đã đóng.")
    fields = action.get("fields") or {}
    snapshot_after = plan.snapshot_after(action["action_id"])
    changes = {}
    if _has_field(fields, "name", snapshot_after, nullable=False):
        name = str(fields["name"]).strip()
        if not name or len(name) > 200:
            raise CoreAPIError(
                "VALIDATION_ERROR", "Tên chu kỳ làm việc không hợp lệ.", status_code=422
            )
        changes["name"] = name
    if _has_field(fields, "goal", snapshot_after, nullable=False):
        changes["goal"] = fields["goal"] or ""
    if _has_field(fields, "start_date", snapshot_after, nullable=True):
        changes["start_date"] = _parse_date_value(fields["start_date"], "start_date")
    if _has_field(fields, "end_date", snapshot_after, nullable=True):
        changes["end_date"] = _parse_date_value(fields["end_date"], "end_date")
    sprint = update_sprint_locked(project, sprint, actor, changes)
    return {
        "action_id": action["action_id"],
        "type": "update_sprint",
        "resource_type": "sprint",
        "resource_id": str(sprint.pk),
        "version": sprint.version,
        "task_code": None,
        "title": sprint.name,
    }


def _apply_start_sprint(project, actor, action, created_sprints):
    sprint = _resolve_sprint_ref(action["target"], created_sprints, project)
    sprint = start_sprint_locked(project, sprint, actor)
    return {
        "action_id": action["action_id"],
        "type": "start_sprint",
        "resource_type": "sprint",
        "resource_id": str(sprint.pk),
        "version": sprint.version,
        "task_code": None,
        "title": sprint.name,
    }


def _apply_complete_sprint(project, actor, action, created_sprints):
    sprint = _resolve_sprint_ref(action["target"], created_sprints, project)
    unfinished = action.get("unfinished_tasks")
    raw_target_sprint = action.get("target_sprint")
    if unfinished == "move":
        if raw_target_sprint is None:
            raise CoreAPIError(
                "VALIDATION_ERROR",
                "Vui lòng chọn chu kỳ đích để chuyển tiếp công việc chưa hoàn thành.",
                status_code=422,
            )
        target_sprint = _resolve_sprint_ref(raw_target_sprint, created_sprints, project)
        target_id = target_sprint.pk
    else:
        if raw_target_sprint is not None:
            raise CoreAPIError(
                "VALIDATION_ERROR",
                "Không thể chỉ định chu kỳ đích khi đưa công việc về danh sách chờ.",
                status_code=422,
            )
        target_id = None
    close_sprint_locked(project, sprint, actor, target_id)
    sprint.refresh_from_db(fields=["version", "name"])
    return {
        "action_id": action["action_id"],
        "type": "complete_sprint",
        "resource_type": "sprint",
        "resource_id": str(sprint.pk),
        "version": sprint.version,
        "task_code": None,
        "title": sprint.name,
    }


def _apply_add_comment(project, actor, action, created_tasks):
    target = action["target"]
    if "action_id" in target or "task_id" in target:
        task = _resolve_task_ref(target, created_tasks, project)
        task_id = task.pk
    else:
        if UUID(str(target["project_id"])) != project.pk:
            raise CoreAPIError(
                "PLAN_MISMATCH",
                "Mục tiêu bình luận không khớp với dự án hiện tại.",
                status_code=409,
            )
        task_id = None
    mentioned = [UUID(str(uid)) for uid in (action.get("mentioned_user_ids") or [])]
    reply = comment_command(
        actor,
        project.pk,
        {"content_html": action["content_html"], "mentioned_user_ids": mentioned},
        task_id=task_id,
    )
    envelope = reply.data
    comment = envelope.get("data", envelope) if isinstance(envelope, dict) else envelope
    return {
        "action_id": action["action_id"],
        "type": "add_comment",
        "resource_type": "comment",
        "resource_id": str(comment["id"]),
        "version": None,
        "task_code": None,
        "title": None,
    }


def _require_writable_plan_project(project) -> None:
    if project.archived_at is not None or not is_project_classroom_writable(project):
        raise CoreAPIError(
            "INVALID_OPERATION",
            _ARCHIVED_PROJECT_READONLY_MESSAGE,
            status_code=400,
        )


def _apply_plan_action(project, actor, verified, action, created_tasks, created_sprints):
    action_type = action["type"]
    if action_type == "create_task":
        return _apply_create_task(project, actor, verified, action, created_tasks, created_sprints)
    if action_type == "update_task":
        return _apply_update_task(project, actor, verified, action, created_sprints)
    if action_type == "create_sprint":
        return _apply_create_sprint(project, actor, action, created_sprints)
    if action_type == "update_sprint":
        return _apply_update_sprint(project, actor, verified, action)
    if action_type == "start_sprint":
        return _apply_start_sprint(project, actor, action, created_sprints)
    if action_type == "complete_sprint":
        return _apply_complete_sprint(project, actor, action, created_sprints)
    if action_type == "add_comment":
        return _apply_add_comment(project, actor, action, created_tasks)
    return None


def _apply_ordered_actions(project, actor, verified):
    ordered = _ordered_actions(verified.actions)
    created_tasks = {}
    created_sprints = {}
    results = []
    for action in ordered:
        item_result = _apply_plan_action(
            project, actor, verified, action, created_tasks, created_sprints
        )
        if item_result is not None:
            results.append(item_result)
    return results


def apply_chat_plan(actor, project_id, payload, scope, *, bearer=None, trace_id=None):
    """Verify an AI chat plan with AI Service and apply all actions in one transaction."""
    project = visible_project(actor, project_id, for_write=True)
    _require_writable_plan_project(project)
    plan_id = payload["plan_id"]
    version = payload["version"]
    digest = payload["digest"]
    request_body = {
        "project_id": str(project.pk),
        "plan_id": str(plan_id),
        "version": version,
        "digest": digest,
    }

    existing_scope = lookup_receipt(scope, request_body)
    if existing_scope is not None:
        return replay_response(existing_scope)

    item_key = _plan_item_key(project.pk)
    if lookup_ai_receipt(str(plan_id), item_key) is not None:
        raise CoreAPIError(
            "AI_OPERATION_CONFLICT",
            "Kế hoạch này đã được áp dụng trước đó.",
            status_code=409,
        )

    adapter = ai_chat_client()
    verify_kwargs = {
        "project_id": project.pk,
        "plan_id": plan_id,
        "version": version,
        "digest": digest,
        "trace_id": trace_id,
    }
    if getattr(adapter, "accepts_bearer", False):
        verify_kwargs["bearer"] = bearer
    verified = adapter.verify(**verify_kwargs)

    with transaction.atomic():
        project = lock_project(project.pk)
        visible_project(actor, project.pk, for_write=True)
        _require_writable_plan_project(project)
        member = active_member(project, actor)
        if member is None:
            raise CoreAPIError(
                "INSUFFICIENT_PERMISSION",
                "Bạn không có quyền áp dụng kế hoạch trên dự án này.",
                status_code=403,
            )

        receipt, fresh = claim_receipt(scope, request_body)
        if not fresh:
            return replay_response(receipt)
        if lookup_ai_receipt(str(verified.plan_id), item_key) is not None:
            raise CoreAPIError(
                "AI_OPERATION_CONFLICT",
                "Kế hoạch này đã được áp dụng trước đó.",
                status_code=409,
            )
        bind_ai_receipt(receipt, str(verified.plan_id), item_key)

        _lock_and_verify_targets(project, actor, member, verified)
        results = _apply_ordered_actions(project, actor, verified)

        project.refresh_from_db(fields=["board_revision"])
        data = {
            "plan_id": str(verified.plan_id),
            "project_id": str(project.pk),
            "version": verified.version,
            "digest": verified.digest,
            "applied_at": timezone.now().isoformat(),
            "board_revision": project.board_revision,
            "applied_count": len(results),
            "results": results,
        }
        return finish_receipt(
            receipt,
            data,
            status=200,
            message="Đã áp dụng kế hoạch AI vào dự án.",
        )


def get_chat_plan_receipt(actor, project_id, plan_id):
    """Fetch committed Work receipt for an applied AI chat plan inside the project."""
    project = visible_project(actor, project_id)
    receipt = lookup_ai_receipt(str(plan_id), _plan_item_key(project.pk))
    if receipt is None:
        raise CoreAPIError(
            "PLAN_RECEIPT_NOT_FOUND",
            "Kế hoạch này chưa được áp dụng trên dự án.",
            status_code=404,
        )
    return replay_response(receipt)
