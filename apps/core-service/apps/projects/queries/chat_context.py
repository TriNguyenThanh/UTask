"""Read models bổ sung cho hội thoại trong phạm vi Project đã khóa và kiểm quyền."""

from django.db.models import Prefetch, Q
from rest_framework.exceptions import NotFound

from apps.accounts.interface import get_user_profiles
from apps.collaboration.models import Comment
from apps.projects.permissions import active_member, is_project_classroom_writable
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task, TaskRelation


def scoped_entity(rows, identifier):
    row = rows.filter(pk=identifier).first()
    if row is None:
        raise NotFound("Không tìm thấy nội dung yêu cầu.")
    return row


def task_data(task, *, include_details=True):
    from apps.projects.queries.ai_context import task_summary

    scopes = task.context_sprints
    data = {
        **task_summary(task),
        "project_id": task.project_id,
        "code": f"{task.project.identifier}-{task.sequence_id}",
        "version": task.version,
        "state_id": task.state_id,
        "parent_id": task.parent_id,
        "sprint_id": scopes[0].sprint_id if scopes else None,
        "assignee_ids": [row.user_id for row in task.assignments.all()][:101],
        "is_blocked": task.is_blocked,
    }
    if include_details:
        data.update(
            description=task.description_stripped,
            acceptance_criteria=task.acceptance_criteria,
            dependencies=[row.task_id for row in task.context_dependencies[:101]],
        )
    return data


def sprint_data(sprint):
    return {
        "id": sprint.pk,
        "project_id": sprint.project_id,
        "name": sprint.name,
        "goal": sprint.goal,
        "status": sprint.status,
        "version": sprint.version,
        "start_date": sprint.start_date,
        "end_date": sprint.end_date,
        "task_ids": list(
            SprintTask.objects.filter(
                sprint=sprint,
                deleted_at__isnull=True,
                task__deleted_at__isnull=True,
                task__archived_at__isnull=True,
            )
            .filter(Q(ended_at__isnull=True) | Q(end_reason__in=["CLOSED", "ROLLED_OVER"]))
            .order_by("task_id")
            .values_list("task_id", flat=True)[:101]
        ),
    }


def page_data(rows, params, serialize, project_id):
    page, size = params.get("page", 1), params.get("page_size", 20)
    total = rows.count()
    start = (page - 1) * size
    return {
        "project_id": project_id,
        "items": [serialize(row) for row in rows[start : start + size]],
        "total": total,
        "page": page,
        "page_size": size,
        "has_more": start + size < total,
        "complete": start == 0 and total <= size,
    }


def chat_context_data(actor, project, domain, params, warnings, base=None):
    include_details = domain != "tasks" or params.get("include_details", True)
    tasks = Task.objects.filter(
        project=project, deleted_at__isnull=True, archived_at__isnull=True
    ).select_related("state", "project")
    prefetches = [
        "assignments",
        Prefetch(
            "sprint_history",
            queryset=SprintTask.objects.filter(ended_at__isnull=True, deleted_at__isnull=True),
            to_attr="context_sprints",
        ),
    ]
    if include_details:
        prefetches.append(
            Prefetch(
                "incoming_relations",
                queryset=TaskRelation.objects.filter(
                    relation_type="BLOCKS",
                    deleted_at__isnull=True,
                    task__project=project,
                    task__deleted_at__isnull=True,
                    task__archived_at__isnull=True,
                ).order_by("task_id"),
                to_attr="context_dependencies",
            )
        )
    else:
        tasks = tasks.defer("description_stripped", "description_html", "acceptance_criteria")
    tasks = tasks.prefetch_related(*prefetches)
    sprints = Sprint.objects.filter(project=project, archived_at__isnull=True)
    if domain == "project":
        states = list(
            project.states.filter(deleted_at__isnull=True)
            .order_by("sequence", "id")
            .values("id", "name", "group", "is_default")[:101]
        )
        return {
            **base,
            "project_id": project.pk,
            "identifier": project.identifier,
            "version": project.version,
            "start_date": project.start_date,
            "end_date": project.end_date,
            "default_state_id": next((row["id"] for row in states if row["is_default"]), None),
            "workflow_states": states,
        }
    if domain == "task":
        return task_data(scoped_entity(tasks, params["task_id"]))
    if domain == "sprint":
        return sprint_data(scoped_entity(sprints, params["sprint_id"]))
    if domain == "sprints":
        return page_data(sprints.order_by("created_at", "id"), params, sprint_data, project.pk)
    if domain == "tasks":
        if params.get("search"):
            search = params["search"]
            sequence = search
            prefix = project.identifier + "-"
            if search.casefold().startswith(prefix.casefold()):
                sequence = search[len(prefix) :]
            tasks = tasks.filter(
                Q(title__icontains=search)
                | Q(description_stripped__icontains=search)
                | Q(
                    sequence_id__in=[sequence]
                    if sequence.isascii() and sequence.isdecimal() and len(sequence) <= 18
                    else []
                )
            )
        for key in ("state_id", "priority", "is_blocked"):
            if key in params:
                if key == "state_id":
                    scoped_entity(project.states.filter(deleted_at__isnull=True), params[key])
                tasks = tasks.filter(**{key: params[key]})
        if "assignee_id" in params:
            if not project.members.filter(user_id=params["assignee_id"], status="ACTIVE").exists():
                raise NotFound("Không tìm thấy thành viên yêu cầu.")
            tasks = tasks.filter(assignments__user_id=params["assignee_id"])
        if "sprint_id" in params:
            sprint = scoped_entity(sprints, params["sprint_id"])
            tasks = tasks.filter(
                sprint_history__sprint=sprint,
                sprint_history__ended_at__isnull=True,
                sprint_history__deleted_at__isnull=True,
            )
        for key, lookup in [("due_date_from", "due_date__gte"), ("due_date_to", "due_date__lte")]:
            if key in params:
                tasks = tasks.filter(**{lookup: params[key]})
        return page_data(
            tasks.order_by("created_at", "id"),
            params,
            lambda row: task_data(row, include_details=include_details),
            project.pk,
        )
    if domain == "comments":
        task = scoped_entity(tasks, params["task_id"])
        rows = (
            Comment.objects.filter(task=task, deleted_at__isnull=True)
            .prefetch_related("mentions")
            .order_by("created_at", "id")
        )

        def serialize(row):
            return {
                "id": row.pk,
                "project_id": project.pk,
                "task_id": task.pk,
                "user_id": row.user_id,
                "content": row.content_stripped,
                "created_at": row.created_at,
                "mention_ids": [mention.user_id for mention in row.mentions.all()][:101],
            }

        return {**page_data(rows, params, serialize, project.pk), "task_id": task.pk}
    if domain == "team":
        members = {row.user_id: row for row in project.members.filter(status="ACTIVE")}
        profiles = get_user_profiles([row["user_id"] for row in base["members"]])
        for row in base["members"]:
            member = members[row["user_id"]]
            row.update(
                display_name=profiles.get(member.user_id, {}).get("display_name", ""),
                role=member.role,
                status=member.status,
            )
        return {
            **base,
            "project_id": project.pk,
            "capacity_unit": "hours/week",
            "workload_unit": "points",
        }
    if domain == "progress":
        return {**base, "project_id": project.pk, "sprint_id": None}
    member = active_member(project, actor)
    writable = bool(member and not project.archived_at and is_project_classroom_writable(project))
    leader = bool(writable and member.role == "LEADER")
    actions = {
        action: leader
        for action in [
            "create_task",
            "create_sprint",
            "update_sprint",
            "start_sprint",
            "complete_sprint",
        ]
    }
    actions["update_task"] = writable
    actions["add_comment"] = writable
    return {
        "project_id": project.pk,
        "actor_id": actor.id,
        "actions": actions,
        "allowed_actions": [key for key, allowed in actions.items() if allowed],
    }
