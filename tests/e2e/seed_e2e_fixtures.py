"""Seed isolated fixtures in Core DB for Playwright UI/E2E tests (US-01 to US-05).

Intended to be executed inside the running core-service container via:
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell
"""

import json
import secrets
from datetime import timedelta
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import GlobalRole, User
from apps.accounts.roles import ROLE_SEEDS
from apps.courses.access_codes import code_hash
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.integrations.models import TaskGitHubLink
from apps.projects.models import Project, ProjectMember, State
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task, TaskAssignment

ENV_START_MARKER = "__UTASK_E2E_ENV_START__"
ENV_END_MARKER = "__UTASK_E2E_ENV_END__"


def _ensure_global_roles() -> None:
    """Guarantee canonical Identity global roles exist before user creation."""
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
    """Create an active, email-verified user with populated profile display_name."""
    email = f"btl.e2e.{prefix}.{tag}@utask.local"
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
    """Seed isolated classroom/group/project/sprint/task fixtures for browser E2E tests."""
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
                first_name="Trưởng Nhóm",
                last_name="Nguyễn",
            ),
            "member1": _create_verified_user(
                "member1", tag, run_password, first_name="Thành Viên", last_name="Trần"
            ),
            "member2": _create_verified_user(
                "member2",
                tag,
                run_password,
                first_name="Thành Viên Hai",
                last_name="Lê",
            ),
            "joiner": _create_verified_user(
                "joiner",
                tag,
                run_password,
                first_name="Sinh Viên Mới",
                last_name="Phạm",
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
            code=f"BTLE_{tag.upper()}",
            name=f"Đồ án Kiểm thử E2E ({tag})",
        )
        section = ClassSection.objects.create(
            course=course,
            code=f"SEE_{tag.upper()}",
            name=f"Lớp E2E ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
        )
        ClassTeacher.objects.create(
            class_section=section, user_id=users["teacher"].id, role="PRIMARY"
        )

        enrollments = {
            key: Enrollment.objects.create(
                class_section=section,
                user_id=users[key].id,
                status="ACTIVE",
                source="SELF",
            )
            for key in ("leader", "member1", "member2", "joiner")
        }

        invite_code = f"E2E{tag.upper()}"
        group = StudyGroup.objects.create(
            class_section=section,
            name=f"Nhóm E2E {tag.upper()}",
            status="ACTIVE",
            is_recruiting=True,
            invite_code_hash=code_hash(invite_code),
            invite_expires_at=now + timedelta(days=7),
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
        for member_key in ("member1", "member2"):
            GroupMember.objects.create(
                class_section=section,
                group=group,
                enrollment=enrollments[member_key],
                role="MEMBER",
                status="ACTIVE",
                joined_at=joined_at,
            )

        project_identifier = f"E2{tag.upper()}"
        project = Project.objects.create(
            identifier=project_identifier,
            name=f"Dự án E2E {tag.upper()}",
            description="Dự án kiểm thử tự động UI/E2E bằng Playwright và Page Object Model.",
            target_goals="Kiểm chứng đầy đủ 5 User Story trọng tâm.",
            tech_stack={"backend": ["Django"], "frontend": ["React", "TypeScript"]},
            classroom_group_id=str(group.id),
            class_id=str(section.id),
            group_source_version=1,
            current_task_sequence=2,
            github_connection_status="CONNECTED",
            github_repo_id=f"2001{tag}",
            github_repo_owner="utask-demo",
            github_repo_name="utask-sample",
            github_default_branch="main",
            github_connection_generation=1,
            github_connection_version=1,
        )
        GroupProjectLink.objects.create(
            class_section=section,
            group=group,
            project_id=project.id,
        )

        todo_state = State.objects.create(
            project=project,
            name="Cần làm",
            slug="todo",
            color="#64748B",
            sequence=1000.0,
            group="UNSTARTED",
            is_default=True,
        )
        State.objects.create(
            project=project,
            name="Đang làm",
            slug="in-progress",
            color="#2563EB",
            sequence=2000.0,
            group="STARTED",
            is_default=False,
        )
        State.objects.create(
            project=project,
            name="Hoàn thành",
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
        for member_key in ("member1", "member2"):
            ProjectMember.objects.create(
                project=project,
                user_id=users[member_key].id,
                role="MEMBER",
                status="ACTIVE",
                joined_at=joined_at,
            )

        sprint = Sprint.objects.create(
            project=project,
            name="Sprint 1 - E2E",
            goal="Kiểm thử bảng công việc và cảnh báo trở ngại",
            status="ACTIVE",
            start_date=today - timedelta(days=3),
            end_date=today + timedelta(days=11),
            started_at=now - timedelta(days=3),
            sort_order=65535.0,
            version=1,
        )

        block_task = Task.objects.create(
            project=project,
            sequence_id=1,
            state=todo_state,
            title="Xử lý cảnh báo công việc bị chặn E2E",
            description_stripped="Task để kiểm thử luồng đánh dấu và bỏ đánh dấu bị chặn.",
            created_by_user_id=users["leader"].id,
        )
        github_task = Task.objects.create(
            project=project,
            sequence_id=2,
            state=todo_state,
            title="Liên kết Pull Request GitHub E2E",
            description_stripped="Task đã có liên kết PR #42 được xác nhận trong cơ sở dữ liệu.",
            created_by_user_id=users["leader"].id,
        )

        TaskAssignment.objects.create(task=block_task, user_id=users["member1"].id)
        TaskAssignment.objects.create(task=github_task, user_id=users["member1"].id)
        SprintTask.objects.create(
            sprint=sprint,
            task=block_task,
            added_at=now,
            scope_change_reason="Khởi tạo công việc kiểm thử UI bị chặn",
        )
        SprintTask.objects.create(
            sprint=sprint,
            task=github_task,
            added_at=now,
            scope_change_reason="Khởi tạo công việc kiểm thử liên kết GitHub",
        )

        TaskGitHubLink.objects.create(
            task=github_task,
            github_repo_id=project.github_repo_id,
            connection_generation=1,
            source_version=1,
            confirmation_status="CONFIRMED",
            confirmed_by_user_id=users["member1"].id,
            confirmed_at=now,
            link_type="PULL_REQUEST",
            github_ref_id="42",
            github_title="feat: E2E confirmed Pull Request #42",
            github_status="OPEN",
            github_url="https://github.com/utask-demo/utask-sample/pull/42",
            is_verified=True,
            created_by_user_id=users["member1"].id,
            synced_at=now,
        )

    payload = {
        "tag": tag,
        "password": run_password,
        "leader_email": users["leader"].email,
        "leader_name": users["leader"].profile.display_name,
        "member1_email": users["member1"].email,
        "member1_name": users["member1"].profile.display_name,
        "joiner_email": users["joiner"].email,
        "joiner_name": users["joiner"].profile.display_name,
        "class_id": str(section.id),
        "group_id": str(group.id),
        "group_name": group.name,
        "invite_code": invite_code,
        "project_id": str(project.id),
        "project_name": project.name,
        "project_identifier": project_identifier,
        "sprint_id": str(sprint.id),
        "sprint_name": sprint.name,
        "block_task_id": str(block_task.id),
        "block_task_key": f"{project_identifier}-1",
        "github_task_id": str(github_task.id),
        "github_task_key": f"{project_identifier}-2",
    }
    print(ENV_START_MARKER)
    print(json.dumps(payload, ensure_ascii=False))
    # ASCII-escaped: PowerShell decodes docker stdout with the console code page and would corrupt Vietnamese names.
    print(json.dumps(payload, ensure_ascii=True))
    print(ENV_END_MARKER)


if __name__ in {"__main__", "django.core.management.commands.shell"}:
    main()
