"""Seed isolated test fixtures into local Core DB for BTL Postman/Newman API tests.

Intended to be executed inside the running core-service container via:
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell

Creates a fresh set of uniquely tagged users, course, class sections, study groups,
projects, workflow states, tasks, and GitHub links without modifying existing rows.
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
from apps.tasks.models import Task, TaskAssignment

ENV_START_MARKER = "__UTASK_POSTMAN_ENV_START__"
ENV_END_MARKER = "__UTASK_POSTMAN_ENV_END__"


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
    first_name: str = "BTL",
    last_name: str = "User",
) -> User:
    """Create an active, email-verified user for isolated API test runs."""
    email = f"btl.api.{prefix}.{tag}@utask.local"
    user = User.objects.create_user(
        email=email,
        password=password,
        first_name=first_name,
        last_name=last_name,
        global_role_code=role_code,
    )
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    return user


def _create_study_group(
    section: ClassSection,
    name: str,
    invite_code: str,
    *,
    status: str = "ACTIVE",
    expires_delta: timedelta,
    now,
) -> StudyGroup:
    """Create a study group with hashed invite code and exact expiry boundary."""
    return StudyGroup.objects.create(
        class_section=section,
        name=name,
        status=status,
        is_recruiting=(status == "ACTIVE"),
        invite_code_hash=code_hash(invite_code),
        invite_expires_at=now + expires_delta,
        source_version=1,
    )


def _make_postman_env(values: dict[str, str], run_tag: str) -> dict:
    """Format seeded identifiers and credentials as a Postman Environment JSON."""
    return {
        "id": str(uuid4()),
        "name": f"UTask Local Docker BTL ({run_tag})",
        "values": [
            {"key": key, "value": str(value), "type": "default", "enabled": True}
            for key, value in values.items()
        ],
        "_postman_variable_scope": "environment",
    }


def main() -> None:
    """Seed isolated fixtures and print the Postman Environment JSON payload."""
    tag = uuid4().hex[:6]
    run_password = f"Utk!{secrets.token_hex(8)}aA9"
    now = timezone.now()
    today = now.date()
    joined_at = now - timedelta(days=2)
    left_at = now - timedelta(days=1)

    with transaction.atomic():
        _ensure_global_roles()

        users = {
            "leader": _create_verified_user("leader", tag, run_password, last_name="Leader"),
            "member1": _create_verified_user("member1", tag, run_password, last_name="Member1"),
            "member2": _create_verified_user("member2", tag, run_password, last_name="Member2"),
            "left_member": _create_verified_user("left", tag, run_password, last_name="LeftMember"),
            "joiner": _create_verified_user("joiner", tag, run_password, last_name="Joiner"),
            "extra": _create_verified_user("extra", tag, run_password, last_name="Extra"),
            "outsider": _create_verified_user("outsider", tag, run_password, last_name="Outsider"),
            "group2_leader": _create_verified_user(
                "g2leader", tag, run_password, last_name="Group2Leader"
            ),
            "teacher": _create_verified_user(
                "teacher", tag, run_password, role_code="TEACHER", last_name="Teacher"
            ),
        }

        course = Course.objects.create(
            code=f"BTL_{tag.upper()}",
            name=f"Kiểm thử phần mềm UTask ({tag})",
        )
        section1 = ClassSection.objects.create(
            course=course,
            code=f"SE_{tag.upper()}_1",
            name=f"Lớp BTL 01 ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=4,
        )
        section2 = ClassSection.objects.create(
            course=course,
            code=f"SE_{tag.upper()}_2",
            name=f"Lớp BTL 02 ({tag})",
            term="2026-2",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=4,
        )

        ClassTeacher.objects.create(
            class_section=section1, user_id=users["teacher"].id, role="PRIMARY"
        )

        enrollments = {
            key: Enrollment.objects.create(
                class_section=section1,
                user_id=users[key].id,
                status="ACTIVE",
                source="SELF",
            )
            for key in (
                "leader",
                "member1",
                "member2",
                "left_member",
                "joiner",
                "extra",
                "group2_leader",
            )
        }
        Enrollment.objects.create(
            class_section=section2,
            user_id=users["outsider"].id,
            status="ACTIVE",
            source="SELF",
        )

        valid_group_code = f"JOIN{tag.upper()}1"
        group2_code = f"JOIN{tag.upper()}2"
        expired_group_code = f"EXP{tag.upper()}"
        archived_group_code = f"ARC{tag.upper()}"

        group1 = _create_study_group(
            section1,
            f"Nhóm BTL Chính ({tag})",
            valid_group_code,
            expires_delta=timedelta(days=7),
            now=now,
        )
        group2 = _create_study_group(
            section1,
            f"Nhóm BTL Dự Phòng ({tag})",
            group2_code,
            expires_delta=timedelta(days=7),
            now=now,
        )
        _create_study_group(
            section1,
            f"Nhóm Hết Hạn ({tag})",
            expired_group_code,
            expires_delta=timedelta(hours=-1),
            now=now,
        )
        _create_study_group(
            section1,
            f"Nhóm Đã Lưu Trữ ({tag})",
            archived_group_code,
            status="ARCHIVED",
            expires_delta=timedelta(days=7),
            now=now,
        )

        # Group 1 starts with 3 ACTIVE members (max=4) + 1 LEFT historical member
        GroupMember.objects.create(
            class_section=section1,
            group=group1,
            enrollment=enrollments["leader"],
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        for member_key in ("member1", "member2"):
            GroupMember.objects.create(
                class_section=section1,
                group=group1,
                enrollment=enrollments[member_key],
                role="MEMBER",
                status="ACTIVE",
                joined_at=joined_at,
            )
        GroupMember.objects.create(
            class_section=section1,
            group=group1,
            enrollment=enrollments["left_member"],
            role="MEMBER",
            status="LEFT",
            joined_at=joined_at,
            left_at=left_at,
        )
        GroupMember.objects.create(
            class_section=section1,
            group=group2,
            enrollment=enrollments["group2_leader"],
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )

        project1 = Project.objects.create(
            identifier=f"AP{tag.upper()}",
            name=f"Dự án BTL API ({tag})",
            description="Dự án phục vụ kiểm thử tự động Postman và Newman.",
            classroom_group_id=str(group1.id),
            class_id=str(section1.id),
            group_source_version=1,
            current_task_sequence=2,
            github_connection_status="CONNECTED",
            github_repo_id=f"1001{tag}",
            github_repo_owner="utask-demo",
            github_repo_name="utask-sample",
            github_default_branch="main",
            github_connection_generation=1,
            github_connection_version=1,
        )
        GroupProjectLink.objects.create(
            class_section=section1,
            group=group1,
            project_id=project1.id,
        )

        todo_state = State.objects.create(
            project=project1,
            name="Todo",
            slug="todo",
            color="#64748B",
            sequence=1000.0,
            group="UNSTARTED",
            is_default=True,
        )
        done_state = State.objects.create(
            project=project1,
            name="Done",
            slug="done",
            color="#16A34A",
            sequence=2000.0,
            group="COMPLETED",
            is_default=False,
        )

        ProjectMember.objects.create(
            project=project1,
            user_id=users["leader"].id,
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        for member_key in ("member1", "member2"):
            ProjectMember.objects.create(
                project=project1,
                user_id=users[member_key].id,
                role="MEMBER",
                status="ACTIVE",
                joined_at=joined_at,
            )
        ProjectMember.objects.create(
            project=project1,
            user_id=users["left_member"].id,
            role="MEMBER",
            status="LEFT",
            joined_at=joined_at,
            left_at=left_at,
        )

        completed_task = Task.objects.create(
            project=project1,
            sequence_id=1,
            state=done_state,
            title="Công việc đã hoàn thành (seed kiểm thử chặn)",
            created_by_user_id=users["leader"].id,
            completed_at=now,
        )
        github_task = Task.objects.create(
            project=project1,
            sequence_id=2,
            state=todo_state,
            title="Công việc gắn liên kết GitHub (seed kiểm thử)",
            created_by_user_id=users["leader"].id,
        )
        TaskAssignment.objects.create(task=github_task, user_id=users["member1"].id)

        confirmed_pr_link = TaskGitHubLink.objects.create(
            task=github_task,
            github_repo_id=project1.github_repo_id,
            connection_generation=1,
            source_version=1,
            confirmation_status="CONFIRMED",
            confirmed_by_user_id=users["member1"].id,
            confirmed_at=now,
            link_type="PULL_REQUEST",
            github_ref_id="42",
            github_title="feat: implement github task links",
            github_status="OPEN",
            github_url="https://github.com/utask-demo/utask-sample/pull/42",
            is_verified=True,
            created_by_user_id=users["member1"].id,
            synced_at=now,
        )
        candidate_commit_link = TaskGitHubLink.objects.create(
            task=github_task,
            github_repo_id=project1.github_repo_id,
            connection_generation=1,
            source_version=1,
            confirmation_status="PENDING",
            link_type="COMMIT",
            github_ref_id="a1b2c3d",
            github_title="chore: wire task reference",
            github_status=None,
            github_url="https://github.com/utask-demo/utask-sample/commit/a1b2c3d",
            is_verified=True,
            created_by_user_id=users["member1"].id,
            synced_at=now,
        )

        project2 = Project.objects.create(
            identifier=f"UN{tag.upper()}",
            name=f"Dự án Chưa Kết Nối GitHub ({tag})",
            description="Dự án dùng để kiểm tra lỗi khi chưa nối GitHub.",
            classroom_group_id=str(group2.id),
            class_id=str(section1.id),
            group_source_version=1,
            current_task_sequence=1,
            github_connection_status=None,
            github_repo_id=None,
        )
        unconnected_todo = State.objects.create(
            project=project2,
            name="Todo",
            slug="todo",
            color="#64748B",
            sequence=1000.0,
            group="UNSTARTED",
            is_default=True,
        )
        ProjectMember.objects.create(
            project=project2,
            user_id=users["leader"].id,
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        ProjectMember.objects.create(
            project=project2,
            user_id=users["member1"].id,
            role="MEMBER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        unconnected_task = Task.objects.create(
            project=project2,
            sequence_id=1,
            state=unconnected_todo,
            title="Công việc ở dự án chưa kết nối GitHub",
            created_by_user_id=users["leader"].id,
        )
        TaskAssignment.objects.create(task=unconnected_task, user_id=users["member1"].id)

    env_payload = _make_postman_env(
        {
            "base_url": "http://localhost:8080",
            "password": run_password,
            "leader_email": users["leader"].email,
            "member1_email": users["member1"].email,
            "member2_email": users["member2"].email,
            "joiner_email": users["joiner"].email,
            "extra_student_email": users["extra"].email,
            "outsider_email": users["outsider"].email,
            "teacher_email": users["teacher"].email,
            "leader_id": str(users["leader"].id),
            "member1_id": str(users["member1"].id),
            "member2_id": str(users["member2"].id),
            "left_member_id": str(users["left_member"].id),
            "outsider_id": str(users["outsider"].id),
            "leader_token": "",
            "member1_token": "",
            "member2_token": "",
            "joiner_token": "",
            "extra_token": "",
            "outsider_token": "",
            "teacher_token": "",
            "course_id": str(course.id),
            "class_id": str(section1.id),
            "group_id": str(group1.id),
            "project_id": str(project1.id),
            "unconnected_project_id": str(project2.id),
            "unconnected_task_id": str(unconnected_task.id),
            "completed_task_id": str(completed_task.id),
            "github_task_id": str(github_task.id),
            "confirmed_pr_link_id": str(confirmed_pr_link.id),
            "candidate_commit_link_id": str(candidate_commit_link.id),
            "valid_group_code": valid_group_code,
            "group2_code": group2_code,
            "expired_group_code": expired_group_code,
            "archived_group_code": archived_group_code,
            "join_idem_key": str(uuid4()),
            "create_task_idem_key": str(uuid4()),
            "confirm_link_idem_key": str(uuid4()),
            "unknown_uuid": str(uuid4()),
            "created_task_id": "",
            "created_task_code": "",
        },
        run_tag=tag,
    )
    print(ENV_START_MARKER)
    print(json.dumps(env_payload, ensure_ascii=False))
    print(ENV_END_MARKER)


if __name__ in {"__main__", "django.core.management.commands.shell"}:
    main()
