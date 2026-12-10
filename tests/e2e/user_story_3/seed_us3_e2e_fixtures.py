"""Tạo dữ liệu cô lập trong Core DB và Redis cho Playwright E2E full-stack (US3).

Chạy bên trong container core-service qua:
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell
"""

from __future__ import annotations

import json
import secrets
from datetime import timedelta
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import GlobalRole, User
from apps.accounts.roles import ROLE_SEEDS
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.integrations.models import TaskGitHubLink
from apps.projects.models import Project, ProjectMember, State
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task, TaskAssignment

ENV_START_MARKER = "__UTASK_US3_E2E_ENV_START__"
ENV_END_MARKER = "__UTASK_US3_E2E_ENV_END__"

LINK_TITLE = "US3-1 triển khai phân quyền"
REMOVE_LINK_TITLE = "US3-1 liên kết đã xác nhận cần gỡ"
AI_DRAFT_TASK_TITLE = "Viết kiểm thử phân quyền từ đề xuất AI"
AI_PREVIEW_TASK_TITLE = "Bản nháp đề xuất AI trước khi xác nhận"
_TASK_ID_PK_KEY = "task_id_pk"


def _ensure_global_roles() -> None:
    for code, name, description in ROLE_SEEDS:
        GlobalRole.objects.get_or_create(
            code=code,
            defaults={"name": name, "description": description},
        )


def _create_verified_user(
    prefix: str,
    tag: str,
    password: str,
    *,
    role_code: str = "STUDENT",
    first_name: str,
    last_name: str,
) -> User:
    email = f"us3.e2e.{prefix}.{tag}@utask.local"
    user = User.objects.create_user(
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        global_role_code=role_code,
        profile_fields={},
    )
    user.profile.display_name = f"{last_name} {first_name}".strip()
    user.profile.save(update_fields=["display_name"])
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    return user


def main() -> None:
    """Seed dữ liệu cô lập từng lượt chạy và nạp snapshot GitHub activity vào Redis."""
    tag = uuid4().hex[:6]
    run_password = f"Utk!{secrets.token_hex(8)}aA9"
    now = timezone.now()
    today = now.date()
    joined_at = now - timedelta(days=2)

    with transaction.atomic():
        _ensure_global_roles()
        users = {
            "leader": _create_verified_user(
                "leader",
                tag,
                run_password,
                first_name="Hoàng Nam",
                last_name="Nguyễn",
            ),
            "member": _create_verified_user(
                "member",
                tag,
                run_password,
                first_name="Thảo Linh",
                last_name="Đặng",
            ),
            "teacher": _create_verified_user(
                "teacher",
                tag,
                run_password,
                role_code="TEACHER",
                first_name="Giảng Viên",
                last_name="TS.",
            ),
        }

        course = Course.objects.create(
            created_by_id=users["teacher"].id,
            code=f"US3E_{tag.upper()}",
            name=f"Đồ án Kiểm thử US3 ({tag})",
        )
        section = ClassSection.objects.create(
            course=course,
            code=f"SE3_{tag.upper()}",
            name=f"Lớp E2E US3 ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
        )
        ClassTeacher.objects.create(
            class_section=section,
            user_id=users["teacher"].id,
            role="PRIMARY",
        )

        enrollments = {
            key: Enrollment.objects.create(
                class_section=section,
                user_id=users[key].id,
                status="ACTIVE",
                source="SELF",
            )
            for key in ("leader", "member")
        }
        group = StudyGroup.objects.create(
            class_section=section,
            name=f"Nhóm US3 {tag.upper()}",
            status="ACTIVE",
            source_version=1,
        )
        GroupMember.objects.create(
            class_section=section,
            group=group,
            enrollment=enrollments["leader"],
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        GroupMember.objects.create(
            class_section=section,
            group=group,
            enrollment=enrollments["member"],
            role="MEMBER",
            status="ACTIVE",
            joined_at=joined_at,
        )

        project_identifier = f"U3{tag[:4].upper()}"
        project_name = f"Dự án kiểm thử US3 ({tag.upper()})"
        repo_id = f"5001{tag}"
        project = Project.objects.create(
            identifier=project_identifier,
            name=project_name,
            description="Dự án E2E full-stack cho User Story 3.",
            target_goals="Kiểm chứng UI/API/DB trên stack thật qua localhost:8080.",
            tech_stack={"backend": ["Django"], "frontend": ["React", "TypeScript"]},
            classroom_group_id=str(group.id),
            class_id=str(section.id),
            group_source_version=1,
            version=1,
            current_task_sequence=8,
            github_connection_status="CONNECTED",
            github_repo_id=repo_id,
            github_repo_owner="nhom-nexus",
            github_repo_name="nexus",
            github_default_branch="main",
            github_connection_generation=1,
            github_connection_version=1,
            github_synced_at=now,
        )
        GroupProjectLink.objects.create(
            class_section=section,
            group=group,
            project_id=project.id,
        )

        State.objects.create(
            project=project,
            name="Backlog",
            slug="backlog",
            color="#94A3B8",
            sequence=500.0,
            group="BACKLOG",
            is_default=False,
        )
        todo_state = State.objects.create(
            project=project,
            name="To Do",
            slug="todo",
            color="#64748B",
            sequence=1000.0,
            group="UNSTARTED",
            is_default=True,
        )
        State.objects.create(
            project=project,
            name="In Progress",
            slug="in-progress",
            color="#2563EB",
            sequence=2000.0,
            group="STARTED",
            is_default=False,
        )
        State.objects.create(
            project=project,
            name="Done",
            slug="done",
            color="#16A34A",
            sequence=3000.0,
            group="COMPLETED",
            is_default=False,
        )

        ProjectMember.objects.create(
            project=project,
            user_id=users["leader"].id,
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        ProjectMember.objects.create(
            project=project,
            user_id=users["member"].id,
            role="MEMBER",
            status="ACTIVE",
            joined_at=joined_at,
        )

        sprint = Sprint.objects.create(
            project=project,
            name="Sprint US3 E2E",
            goal="Kiểm thử full-stack User Story 3",
            status="ACTIVE",
            start_date=today - timedelta(days=3),
            end_date=today + timedelta(days=11),
            started_at=now - timedelta(days=3),
            sort_order=65535.0,
            version=1,
        )

        task_specs = [
            ("block_member", "Phân quyền đánh dấu trở ngại (Member)"),
            ("block_leader", "Phân quyền đánh dấu trở ngại (Leader)"),
            ("unblock", "Bỏ đánh dấu trở ngại sau khi xử lý"),
            ("blank_reason", "Kiểm tra nhập lý do rỗng khi đánh dấu"),
            ("confirm_link", "Xác nhận ứng viên liên kết Pull Request"),
            ("remove_link", "Gỡ liên kết Pull Request đã xác nhận"),
            ("ai_member", "Thiết kế phân quyền công việc cho Member"),
            ("ai_leader", "Kiểm tra bản nháp backlog AI trước áp dụng"),
        ]
        seeded_tasks: dict[str, dict[str, str]] = {}
        for seq, (slot, title) in enumerate(task_specs, 1):
            task = Task.objects.create(
                project=project,
                sequence_id=seq,
                state=todo_state,
                title=title,
                description_stripped=f"Dữ liệu cô lập cho ca {slot}.",
                priority="MEDIUM",
                story_points=3,
                due_date=today + timedelta(days=14),
                created_by_user_id=users["leader"].id,
            )
            TaskAssignment.objects.create(task=task, user_id=users["member"].id)
            SprintTask.objects.create(
                sprint=sprint,
                task=task,
                added_at=now,
                scope_change_reason=f"Khởi tạo task kiểm thử E2E ({slot})",
            )
            seeded_tasks[slot] = {
                "id": str(task.id),
                "key": f"{project_identifier}-{seq}",
                "title": title,
                _TASK_ID_PK_KEY: task.id,
            }

        pending_link = TaskGitHubLink.objects.create(
            task_id=seeded_tasks["confirm_link"][_TASK_ID_PK_KEY],
            github_repo_id=repo_id,
            connection_generation=1,
            source_version=1,
            confirmation_status="PENDING",
            link_type="PULL_REQUEST",
            github_ref_id="42",
            github_title=LINK_TITLE,
            github_status="OPEN",
            github_url="https://github.com/nhom-nexus/nexus/pull/42",
            is_verified=True,
            created_by_user_id=users["member"].id,
            synced_at=now,
        )
        confirmed_link = TaskGitHubLink.objects.create(
            task_id=seeded_tasks["remove_link"][_TASK_ID_PK_KEY],
            github_repo_id=repo_id,
            connection_generation=1,
            source_version=1,
            confirmation_status="CONFIRMED",
            confirmed_by_user_id=users["member"].id,
            confirmed_at=now,
            link_type="PULL_REQUEST",
            github_ref_id="43",
            github_title=REMOVE_LINK_TITLE,
            github_status="OPEN",
            github_url="https://github.com/nhom-nexus/nexus/pull/43",
            is_verified=True,
            created_by_user_id=users["member"].id,
            synced_at=now,
        )

    activity_payload = {
        "project_id": str(project.pk),
        "status": "CONNECTED",
        "repo_id": repo_id,
        "repo_owner": "nhom-nexus",
        "repo_name": "nexus",
        "default_branch": "main",
        "connection_generation": 1,
        "open_pull_requests_count": 1,
        "branches": [
            {
                "name": "main",
                "sha": "1111111111111111111111111111111111111111",
                "url": "https://github.com/nhom-nexus/nexus/tree/main",
                "linked_task_ids": [],
            }
        ],
        "commits": [],
        "pull_requests": [
            {
                "id": "43",
                "title": REMOVE_LINK_TITLE,
                "status": "OPEN",
                "url": "https://github.com/nhom-nexus/nexus/pull/43",
                "occurred_at": now.isoformat(),
                "linked_task_ids": [],
            }
        ],
        "issues": [],
        "synced_at": now.isoformat(),
        "cached": False,
    }
    cache.set(f"github-activity:{project.pk}:g1", activity_payload, timeout=1800)

    clean_tasks = {
        slot: {"id": info["id"], "key": info["key"], "title": info["title"]}
        for slot, info in seeded_tasks.items()
    }
    payload = {
        "tag": tag,
        "password": run_password,
        "leader_id": str(users["leader"].id),
        "leader_email": users["leader"].email,
        "leader_name": users["leader"].profile.display_name,
        "member_id": str(users["member"].id),
        "member_email": users["member"].email,
        "member_name": users["member"].profile.display_name,
        "project_id": str(project.id),
        "project_name": project_name,
        "project_identifier": project_identifier,
        "repo_id": repo_id,
        "todo_state_id": str(todo_state.id),
        "confirm_link_id": str(pending_link.id),
        "confirm_link_title": LINK_TITLE,
        "remove_link_id": str(confirmed_link.id),
        "remove_link_title": REMOVE_LINK_TITLE,
        "ai_title": AI_DRAFT_TASK_TITLE,
        "ai_preview_title": AI_PREVIEW_TASK_TITLE,
        "tasks": clean_tasks,
    }
    print(ENV_START_MARKER)
    print(json.dumps(payload, ensure_ascii=True))
    print(ENV_END_MARKER)


if __name__ in {"__main__", "django.core.management.commands.shell"}:
    main()
