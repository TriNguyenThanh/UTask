"""Seed isolated test fixtures into local Core DB for API suite 2 (US2-01..US2-04, US1-03).

Intended to be executed inside the running core-service container via:
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell

Creates an isolated set of uniquely tagged users (SYSTEM_ADMIN, TEACHER, STUDENT,
SUSPENDED), courses, class sections (with active/expired/closed join codes),
study groups, and separate projects for US1-03 (task creation) and US2-04
(status transitions and project progress) without modifying existing rows.
"""

from __future__ import annotations

import json
import secrets
from datetime import timedelta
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
from apps.tasks.models import Task, TaskAssignment

ENV_START_MARKER = "__UTASK_US2_POSTMAN_ENV_START__"
ENV_END_MARKER = "__UTASK_US2_POSTMAN_ENV_END__"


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
    last_name: str = "User",
    account_status: str = AccountStatus.ACTIVE,
) -> User:
    """Create an isolated email-verified user with explicit role and account status."""
    email = f"g15.api.{prefix}.{tag}@utask.local"
    username = f"g15_{prefix}_{tag}"
    user = User.objects.create_user(
        email=email,
        username=username,
        password=password,
        first_name="G15",
        last_name=last_name,
        global_role_code=role_code,
        account_status=account_status,
    )
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    return user


def _create_project_with_states(
    *,
    identifier: str,
    name: str,
    description: str,
    group: StudyGroup,
    section: ClassSection,
    leader: User,
    members: list[User],
    left_member: User,
    joined_at,
    left_at,
) -> tuple[Project, dict[str, State]]:
    """Create a linked project with canonical workflow states and team members."""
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
    ProjectMember.objects.create(
        project=project,
        user_id=left_member.id,
        role="MEMBER",
        status="LEFT",
        joined_at=joined_at,
        left_at=left_at,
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
    return project, states


def _make_postman_env(values: dict[str, str], run_tag: str) -> dict:
    """Format seeded identifiers and credentials as a Postman Environment JSON."""
    return {
        "id": str(uuid4()),
        "name": f"UTask User Story 2 G15 ({run_tag})",
        "values": [
            {"key": key, "value": str(value), "type": "default", "enabled": True}
            for key, value in values.items()
        ],
        "_postman_variable_scope": "environment",
    }


def main() -> None:
    """Seed isolated US2-01..US2-04 & US1-03 fixtures and emit Postman environment JSON."""
    tag = uuid4().hex[:6]
    run_password = f"Utk!{secrets.token_hex(8)}aA9"
    now = timezone.now()
    today = now.date()
    joined_at = now - timedelta(days=3)
    left_at = now - timedelta(days=1)

    with transaction.atomic():
        _ensure_global_roles()

        users = {
            "admin": _create_user(
                "admin", tag, run_password, role_code="SYSTEM_ADMIN", last_name="Admin"
            ),
            "teacher1": _create_user(
                "teacher1", tag, run_password, role_code="TEACHER", last_name="Teacher1"
            ),
            "teacher2": _create_user(
                "teacher2", tag, run_password, role_code="TEACHER", last_name="Teacher2"
            ),
            "leader": _create_user("leader", tag, run_password, last_name="Leader"),
            "member1": _create_user("member1", tag, run_password, last_name="Member1"),
            "member2": _create_user("member2", tag, run_password, last_name="Member2"),
            "left_member": _create_user("left", tag, run_password, last_name="LeftMember"),
            "joiner": _create_user("joiner", tag, run_password, last_name="Joiner"),
            "rejoin_blocked": _create_user("rejoin", tag, run_password, last_name="RejoinBlocked"),
            "outsider": _create_user("outsider", tag, run_password, last_name="Outsider"),
            "logout_student": _create_user("logout", tag, run_password, last_name="LogoutTest"),
            "suspended": _create_user(
                "suspended",
                tag,
                run_password,
                last_name="Suspended",
                account_status=AccountStatus.SUSPENDED,
            ),
        }

        course = Course.objects.create(
            created_by_id=users["teacher1"].id,
            code=f"G15_{tag.upper()}",
            name=f"Kiểm thử phần mềm G15 ({tag})",
        )
        archived_course = Course.objects.create(
            created_by_id=users["teacher1"].id,
            code=f"G15ARC_{tag.upper()}",
            name=f"Môn học đã lưu trữ ({tag})",
            archived_at=now - timedelta(days=5),
        )

        valid_class_code = f"CLS{tag.upper()}1"
        expired_class_code = f"EXP{tag.upper()}1"
        closed_class_code = f"CLD{tag.upper()}1"

        section_seed = ClassSection.objects.create(
            course=course,
            code=f"G15_{tag.upper()}_1",
            name=f"Lớp G15 Chính ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
            join_code_hash=code_hash(valid_class_code),
            join_code_expires_at=now + timedelta(days=7),
        )
        section_expired = ClassSection.objects.create(
            course=course,
            code=f"G15_{tag.upper()}_EXP",
            name=f"Lớp G15 Mã Hết Hạn ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            join_code_hash=code_hash(expired_class_code),
            join_code_expires_at=now - timedelta(hours=1),
        )
        section_closed = ClassSection.objects.create(
            course=course,
            code=f"G15_{tag.upper()}_CLD",
            name=f"Lớp G15 Đã Đóng ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="CLOSED",
            grouping_phase="FORMING",
            join_code_hash=code_hash(closed_class_code),
            join_code_expires_at=now + timedelta(days=7),
        )
        section_other = ClassSection.objects.create(
            course=course,
            code=f"G15_{tag.upper()}_OTH",
            name=f"Lớp G15 Khác ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
        )
        section_workflow = ClassSection.objects.create(
            course=course,
            code=f"G15_{tag.upper()}_WF",
            name=f"Lớp G15 Tiến Độ ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
        )

        for sec in (section_seed, section_expired, section_closed, section_workflow):
            ClassTeacher.objects.create(
                class_section=sec, user_id=users["teacher1"].id, role="PRIMARY"
            )
        ClassTeacher.objects.create(
            class_section=section_other, user_id=users["teacher2"].id, role="PRIMARY"
        )

        enrollments_create = {
            key: Enrollment.objects.create(
                class_section=section_seed,
                user_id=users[key].id,
                status="ACTIVE",
                source="SELF",
            )
            for key in ("leader", "member1", "member2", "left_member")
        }
        enrollments_workflow = {
            key: Enrollment.objects.create(
                class_section=section_workflow,
                user_id=users[key].id,
                status="ACTIVE",
                source="SELF",
            )
            for key in ("leader", "member1", "member2", "left_member")
        }
        Enrollment.objects.create(
            class_section=section_seed,
            user_id=users["rejoin_blocked"].id,
            status="REMOVED",
            source="SELF",
            left_at=left_at,
        )
        Enrollment.objects.create(
            class_section=section_other,
            user_id=users["outsider"].id,
            status="ACTIVE",
            source="SELF",
        )

        group_create = StudyGroup.objects.create(
            class_section=section_seed,
            name=f"Nhóm G15 Tạo Việc ({tag})",
            status="ACTIVE",
            is_recruiting=True,
            source_version=1,
        )
        group_workflow = StudyGroup.objects.create(
            class_section=section_workflow,
            name=f"Nhóm G15 Tiến Độ ({tag})",
            status="ACTIVE",
            is_recruiting=True,
            source_version=1,
        )
        for sec, group, enroll_map in (
            (section_seed, group_create, enrollments_create),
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
            GroupMember.objects.create(
                class_section=sec,
                group=group,
                enrollment=enroll_map["left_member"],
                role="MEMBER",
                status="LEFT",
                joined_at=joined_at,
                left_at=left_at,
            )

        project_create, create_states = _create_project_with_states(
            identifier=f"GC{tag.upper()}",
            name=f"Dự án US1-03 Tạo Công Việc ({tag})",
            description="Dự án cô lập phục vụ kiểm thử US1-03.",
            group=group_create,
            section=section_seed,
            leader=users["leader"],
            members=[users["member1"], users["member2"]],
            left_member=users["left_member"],
            joined_at=joined_at,
            left_at=left_at,
        )
        project_workflow, wf_states = _create_project_with_states(
            identifier=f"GW{tag.upper()}",
            name=f"Dự án US2-04 Trạng Thái & Tiến Độ ({tag})",
            description="Dự án cô lập phục vụ kiểm thử US2-04.",
            group=group_workflow,
            section=section_workflow,
            leader=users["leader"],
            members=[users["member1"], users["member2"]],
            left_member=users["left_member"],
            joined_at=joined_at,
            left_at=left_at,
        )
        project_workflow.current_task_sequence = 2
        project_workflow.save(update_fields=["current_task_sequence"])

        wf_task_assigned = Task.objects.create(
            project=project_workflow,
            sequence_id=1,
            state=wf_states["todo"],
            title="Cập nhật giao diện bảng công việc US2-04",
            priority="HIGH",
            story_points=5,
            due_date=today + timedelta(days=7),
            sort_order=10000.0,
            created_by_user_id=users["leader"].id,
        )
        TaskAssignment.objects.create(task=wf_task_assigned, user_id=users["member1"].id)

        wf_task_other = Task.objects.create(
            project=project_workflow,
            sequence_id=2,
            state=wf_states["todo"],
            title="Công việc đối chứng của Leader (US2-04)",
            priority="MEDIUM",
            story_points=5,
            due_date=today + timedelta(days=10),
            sort_order=20000.0,
            created_by_user_id=users["leader"].id,
        )
        TaskAssignment.objects.create(task=wf_task_other, user_id=users["leader"].id)

    env_payload = _make_postman_env(
        {
            "base_url": "http://localhost:8080",
            "password": run_password,
            "run_tag": tag.upper(),
            "admin_email": users["admin"].email,
            "teacher1_email": users["teacher1"].email,
            "teacher2_email": users["teacher2"].email,
            "leader_email": users["leader"].email,
            "leader_username": users["leader"].username,
            "member1_email": users["member1"].email,
            "member2_email": users["member2"].email,
            "joiner_email": users["joiner"].email,
            "rejoin_blocked_email": users["rejoin_blocked"].email,
            "outsider_email": users["outsider"].email,
            "logout_student_email": users["logout_student"].email,
            "suspended_email": users["suspended"].email,
            "admin_id": str(users["admin"].id),
            "teacher1_id": str(users["teacher1"].id),
            "teacher2_id": str(users["teacher2"].id),
            "leader_id": str(users["leader"].id),
            "member1_id": str(users["member1"].id),
            "member2_id": str(users["member2"].id),
            "left_member_id": str(users["left_member"].id),
            "joiner_id": str(users["joiner"].id),
            "outsider_id": str(users["outsider"].id),
            "admin_token": "",
            "teacher1_token": "",
            "teacher2_token": "",
            "leader_token": "",
            "member1_token": "",
            "member2_token": "",
            "joiner_token": "",
            "rejoin_blocked_token": "",
            "outsider_token": "",
            "logout_test_token": "",
            "course_id": str(course.id),
            "archived_course_id": str(archived_course.id),
            "seed_class_id": str(section_seed.id),
            "valid_class_code": valid_class_code,
            "expired_class_code": expired_class_code,
            "closed_class_code": closed_class_code,
            "created_class_id": "",
            "created_class_code": "",
            "created_class_join_code": "",
            "create_class_idem_key": str(uuid4()),
            "join_class_idem_key": str(uuid4()),
            "project_create_id": str(project_create.id),
            "create_other_state_id": str(create_states["todo"].id),
            "create_task_idem_key": str(uuid4()),
            "created_task_id": "",
            "created_task_code": "",
            "project_workflow_id": str(project_workflow.id),
            "wf_task_assigned_id": str(wf_task_assigned.id),
            "wf_task_other_id": str(wf_task_other.id),
            "wf_state_todo_id": str(wf_states["todo"].id),
            "wf_state_in_progress_id": str(wf_states["in_progress"].id),
            "wf_state_done_id": str(wf_states["done"].id),
            "unknown_uuid": str(uuid4()),
        },
        run_tag=tag,
    )
    print(ENV_START_MARKER)
    print(json.dumps(env_payload, ensure_ascii=False))
    print(ENV_END_MARKER)


if __name__ in {"__main__", "django.core.management.commands.shell"}:
    main()
