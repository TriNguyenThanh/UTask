"""Seed isolated E2E fixtures into local Core DB for E2E suite 2 (US2-01..US2-04, US1-03).

Intended to be executed inside the running core-service container via:
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell

Creates uniquely tagged users (TEACHER, STUDENT), courses, class sections
(for US2-02 course management, US2-03 student join, US1-03 task creation, and
US2-04 status/progress workflow), study groups, linked projects, active sprints,
and initial tasks without disturbing existing database rows.
"""

from __future__ import annotations

import json
import os
import secrets
from datetime import date, timedelta
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import AccountStatus, GlobalRole, User
from apps.accounts.roles import ROLE_SEEDS
from apps.courses.access_codes import code_hash
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.projects.models import Project, ProjectMember, State
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task, TaskAssignment

ENV_START_MARKER = "__UTASK_US2_E2E_ENV_START__"
ENV_END_MARKER = "__UTASK_US2_E2E_ENV_END__"


def _ensure_global_roles() -> None:
    """Guarantee canonical Identity global roles exist before user creation."""
    for code, name, description in ROLE_SEEDS:
        GlobalRole.objects.get_or_create(
            code=code,
            defaults={"name": name, "description": description},
        )


def _create_user(
    prefix: str,
    tag: str,
    password: str,
    *,
    role_code: str = "STUDENT",
    first_name: str = "G15",
    last_name: str = "User",
    account_status: str = AccountStatus.ACTIVE,
) -> User:
    """Create an isolated email-verified user with explicit role and status."""
    email = f"g15.e2e.{prefix}.{tag}@utask.local"
    username = f"g15e2e_{prefix}_{tag}"
    user = User.objects.create_user(
        email=email,
        username=username,
        password=password,
        first_name=first_name,
        last_name=last_name,
        global_role_code=role_code,
        account_status=account_status,
    )
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    return user


def _create_project_with_states_and_sprint(
    *,
    identifier: str,
    name: str,
    description: str,
    group: StudyGroup,
    section: ClassSection,
    leader: User,
    members: list[User],
    joined_at,
    sprint_name: str,
    today: date,
    now,
) -> tuple[Project, dict[str, State], Sprint]:
    """Create a linked project with canonical states, active members, and active sprint."""
    project = Project.objects.create(
        identifier=identifier,
        name=name,
        description=description,
        classroom_group_id=str(group.id),
        class_id=str(section.id),
        group_source_version=1,
        current_task_sequence=0,
    )
    GroupProjectLink.objects.create(
        class_section=section,
        group=group,
        project_id=project.id,
    )
    ProjectMember.objects.create(
        project=project,
        user_id=leader.id,
        role="LEADER",
        status="ACTIVE",
        joined_at=joined_at,
    )
    for member in members:
        ProjectMember.objects.create(
            project=project,
            user_id=member.id,
            role="MEMBER",
            status="ACTIVE",
            joined_at=joined_at,
        )

    state_specs = [
        ("backlog", "Backlog", "backlog", "#64748B", 1000.0, "BACKLOG", False),
        ("todo", "To Do", "to-do", "#94A3B8", 2000.0, "UNSTARTED", True),
        ("in_progress", "In Progress", "in-progress", "#F59E0B", 3000.0, "STARTED", False),
        ("review", "Code Review", "code-review", "#8B5CF6", 4000.0, "REVIEW", False),
        ("done", "Done", "done", "#22C55E", 5000.0, "COMPLETED", False),
    ]
    states = {
        key: State.objects.create(
            project=project,
            name=s_name,
            slug=slug,
            color=color,
            sequence=seq,
            group=group_code,
            is_default=is_default,
        )
        for key, s_name, slug, color, seq, group_code, is_default in state_specs
    }

    sprint = Sprint.objects.create(
        project=project,
        name=sprint_name,
        goal="Sprint đang hoạt động phục vụ kiểm thử E2E User Story 2",
        status=Sprint.Status.ACTIVE,
        start_date=today - timedelta(days=2),
        end_date=today + timedelta(days=12),
        started_at=now - timedelta(days=2),
    )
    return project, states, sprint


def _full_name(user: User) -> str:
    profile = user.profile
    return f"{profile.last_name} {profile.first_name}".strip()


def _resolve_local_today(fallback_today: date) -> date:
    raw = os.environ.get("UTASK_E2E_LOCAL_DATE", "").strip()
    if not raw:
        return fallback_today
    return date.fromisoformat(raw)


def main() -> None:
    """Seed isolated US2-01..US2-04 & US1-03 E2E fixtures and print JSON payload."""
    tag = uuid4().hex[:6]
    run_password = f"Utk!{secrets.token_hex(8)}aA9"
    now = timezone.now()
    today = _resolve_local_today(now.date())
    joined_at = now - timedelta(days=3)

    with transaction.atomic():
        _ensure_global_roles()

        users = {
            "teacher1": _create_user(
                "teacher1",
                tag,
                run_password,
                role_code="TEACHER",
                first_name="Giảng viên",
                last_name=f"G15-{tag}",
            ),
            "teacher2": _create_user(
                "teacher2",
                tag,
                run_password,
                role_code="TEACHER",
                first_name="Giảng viên",
                last_name=f"Khác-{tag}",
            ),
            "leader": _create_user(
                "leader", tag, run_password, first_name="Trưởng nhóm", last_name=f"E2E-{tag}"
            ),
            "member1": _create_user(
                "member1", tag, run_password, first_name="Thành viên 1", last_name=f"E2E-{tag}"
            ),
            "member2": _create_user(
                "member2", tag, run_password, first_name="Thành viên 2", last_name=f"E2E-{tag}"
            ),
            "joiner": _create_user(
                "joiner", tag, run_password, first_name="Sinh viên", last_name=f"Join-{tag}"
            ),
            "outsider": _create_user(
                "outsider", tag, run_password, first_name="Sinh viên", last_name=f"Ngoài-{tag}"
            ),
        }

        course = Course.objects.create(
            created_by_id=users["teacher1"].id,
            code=f"G15E2E_{tag.upper()}",
            name=f"Kiểm thử phần mềm E2E ({tag})",
        )

        join_code = f"E2E{tag.upper()}1"
        section_join = ClassSection.objects.create(
            course=course,
            code=f"G15E2E_{tag.upper()}_JOIN",
            name=f"Lớp E2E Tham Gia ({tag})",
            term="HK2 2026-2027",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
            join_code_hash=code_hash(join_code),
            join_code_expires_at=now + timedelta(days=7),
        )
        section_create = ClassSection.objects.create(
            course=course,
            code=f"G15E2E_{tag.upper()}_CRT",
            name=f"Lớp E2E Tạo Công Việc ({tag})",
            term="HK2 2026-2027",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
        )
        section_workflow = ClassSection.objects.create(
            course=course,
            code=f"G15E2E_{tag.upper()}_WF",
            name=f"Lớp E2E Tiến Độ ({tag})",
            term="HK2 2026-2027",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
        )

        for sec in (section_join, section_create, section_workflow):
            ClassTeacher.objects.create(
                class_section=sec, user_id=users["teacher1"].id, role="PRIMARY"
            )

        enrollments_create = {
            key: Enrollment.objects.create(
                class_section=section_create,
                user_id=users[key].id,
                status="ACTIVE",
                source="SELF",
            )
            for key in ("leader", "member1", "member2")
        }
        enrollments_workflow = {
            key: Enrollment.objects.create(
                class_section=section_workflow,
                user_id=users[key].id,
                status="ACTIVE",
                source="SELF",
            )
            for key in ("leader", "member1", "member2")
        }

        group_create = StudyGroup.objects.create(
            class_section=section_create,
            name=f"Nhóm E2E Tạo Việc ({tag})",
            status="ACTIVE",
            is_recruiting=True,
            source_version=1,
        )
        group_workflow = StudyGroup.objects.create(
            class_section=section_workflow,
            name=f"Nhóm E2E Tiến Độ ({tag})",
            status="ACTIVE",
            is_recruiting=True,
            source_version=1,
        )
        for sec, group, enroll_map in (
            (section_create, group_create, enrollments_create),
            (section_workflow, group_workflow, enrollments_workflow),
        ):
            GroupMember.objects.create(
                class_section=sec,
                group=group,
                enrollment=enroll_map["leader"],
                role="LEADER",
                status="ACTIVE",
                joined_at=joined_at,
            )
            for member_key in ("member1", "member2"):
                GroupMember.objects.create(
                    class_section=sec,
                    group=group,
                    enrollment=enroll_map[member_key],
                    role="MEMBER",
                    status="ACTIVE",
                    joined_at=joined_at,
                )

        project_create, _create_states, _create_sprint = _create_project_with_states_and_sprint(
            identifier=f"EC{tag.upper()}",
            name=f"Dự án E2E US1-03 ({tag})",
            description="Dự án cô lập phục vụ kiểm thử E2E US1-03.",
            group=group_create,
            section=section_create,
            leader=users["leader"],
            members=[users["member1"], users["member2"]],
            joined_at=joined_at,
            sprint_name=f"Sprint US1-03 ({tag})",
            today=today,
            now=now,
        )
        project_workflow, wf_states, wf_sprint = _create_project_with_states_and_sprint(
            identifier=f"EW{tag.upper()}",
            name=f"Dự án E2E US2-04 ({tag})",
            description="Dự án cô lập phục vụ kiểm thử E2E US2-04.",
            group=group_workflow,
            section=section_workflow,
            leader=users["leader"],
            members=[users["member1"], users["member2"]],
            joined_at=joined_at,
            sprint_name=f"Sprint US2-04 ({tag})",
            today=today,
            now=now,
        )
        project_workflow.current_task_sequence = 2
        project_workflow.save(update_fields=["current_task_sequence"])

        wf_task_assigned = Task.objects.create(
            project=project_workflow,
            sequence_id=1,
            state=wf_states["todo"],
            title=f"Cập nhật giao diện US2-04 ({tag})",
            priority="HIGH",
            story_points=5,
            due_date=today,
            sort_order=10000.0,
            created_by_user_id=users["leader"].id,
        )
        TaskAssignment.objects.create(task=wf_task_assigned, user_id=users["member1"].id)
        SprintTask.objects.create(
            sprint=wf_sprint,
            task=wf_task_assigned,
            added_at=now - timedelta(days=1),
            scope_change_reason="Khởi tạo Sprint kiểm thử US2-04",
        )

        wf_task_other = Task.objects.create(
            project=project_workflow,
            sequence_id=2,
            state=wf_states["todo"],
            title=f"Viết test phụ US2-04 ({tag})",
            priority="MEDIUM",
            story_points=5,
            due_date=today + timedelta(days=3),
            sort_order=20000.0,
            created_by_user_id=users["leader"].id,
        )
        SprintTask.objects.create(
            sprint=wf_sprint,
            task=wf_task_other,
            added_at=now - timedelta(days=1),
            scope_change_reason="Khởi tạo Sprint kiểm thử US2-04",
        )

        payload = {
            "tag": tag,
            "password": run_password,
            "today": today.isoformat(),
            "future_due_date": (today + timedelta(days=5)).isoformat(),
            "past_due_date": (today - timedelta(days=2)).isoformat(),
            "course_id": str(course.id),
            "course_code": course.code,
            "course_name": course.name,
            "join_section_id": str(section_join.id),
            "join_section_name": section_join.name,
            "join_code": join_code,
            "create_project_id": str(project_create.id),
            "create_project_identifier": project_create.identifier,
            "create_sprint_name": _create_sprint.name,
            "workflow_project_id": str(project_workflow.id),
            "workflow_project_identifier": project_workflow.identifier,
            "workflow_sprint_name": wf_sprint.name,
            "workflow_task_title": wf_task_assigned.title,
            "workflow_task_key": f"{project_workflow.identifier}-{wf_task_assigned.sequence_id}",
            "teacher1_email": users["teacher1"].email,
            "teacher1_name": _full_name(users["teacher1"]),
            "teacher2_email": users["teacher2"].email,
            "leader_email": users["leader"].email,
            "leader_name": _full_name(users["leader"]),
            "member1_email": users["member1"].email,
            "member1_name": _full_name(users["member1"]),
            "member2_email": users["member2"].email,
            "member2_name": _full_name(users["member2"]),
            "joiner_email": users["joiner"].email,
            "joiner_name": _full_name(users["joiner"]),
            "outsider_email": users["outsider"].email,
            "outsider_name": _full_name(users["outsider"]),
        }

    print(ENV_START_MARKER)
    print(json.dumps(payload, ensure_ascii=False))
    print(ENV_END_MARKER)


main()
