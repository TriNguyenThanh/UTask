"""Seed isolated Security E2E fixtures into local Core DB (SEC-01..SEC-05).

Intended to be executed inside the running core-service container via:
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell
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
from apps.collaboration.models import Comment
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.projects.models import Project, ProjectMember, State
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task, TaskAssignment

ENV_START_MARKER = "__UTASK_SEC_E2E_ENV_START__"
ENV_END_MARKER = "__UTASK_SEC_E2E_ENV_END__"


def _ensure_global_roles() -> None:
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
    first_name: str = "Sec",
    last_name: str = "User",
) -> User:
    email = f"sec.e2e.{prefix}.{tag}@utask.local"
    username = f"sece2e_{prefix}_{tag}"
    user = User.objects.create_user(
        email=email,
        username=username,
        password=password,
        first_name=first_name,
        last_name=last_name,
        global_role_code=role_code,
        account_status=AccountStatus.ACTIVE,
    )
    EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
    return user


def _full_name(user: User) -> str:
    profile = user.profile
    return f"{profile.last_name} {profile.first_name}".strip()


def _resolve_local_today(fallback_today: date) -> date:
    raw = os.environ.get("UTASK_E2E_LOCAL_DATE", "").strip()
    return date.fromisoformat(raw) if raw else fallback_today


def main() -> None:
    """Seed isolated SEC-01..SEC-05 E2E fixtures and print JSON payload."""
    tag = uuid4().hex[:6]
    run_password = f"Utk!{secrets.token_hex(8)}aA9"
    now = timezone.now()
    today = _resolve_local_today(now.date())
    joined_at = now - timedelta(days=3)

    with transaction.atomic():
        _ensure_global_roles()

        teacher = _create_user(
            "teacher",
            tag,
            run_password,
            role_code="TEACHER",
            first_name="Giảng viên",
            last_name=f"Sec-{tag}",
        )
        leader = _create_user(
            "leader", tag, run_password, first_name="Trưởng nhóm", last_name=f"Sec-{tag}"
        )
        member = _create_user(
            "member", tag, run_password, first_name="Thành viên", last_name=f"Sec-{tag}"
        )
        outsider = _create_user(
            "outsider", tag, run_password, first_name="Ngoài dự án", last_name=f"Sec-{tag}"
        )

        course = Course.objects.create(
            created_by_id=teacher.id,
            code=f"SECE2E_{tag.upper()}",
            name=f"An toàn phần mềm E2E ({tag})",
        )
        section = ClassSection.objects.create(
            course=course,
            code=f"SECE2E_{tag.upper()}_01",
            name=f"Lớp Bảo mật E2E ({tag})",
            term="HK2 2026-2027",
            starts_on=today - timedelta(days=14),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=5,
        )
        ClassTeacher.objects.create(class_section=section, user_id=teacher.id, role="PRIMARY")

        enroll_leader = Enrollment.objects.create(
            class_section=section, user_id=leader.id, status="ACTIVE", source="SELF"
        )
        enroll_member = Enrollment.objects.create(
            class_section=section, user_id=member.id, status="ACTIVE", source="SELF"
        )

        group = StudyGroup.objects.create(
            class_section=section,
            name=f"Nhóm Bảo mật ({tag})",
            status="ACTIVE",
            is_recruiting=True,
            source_version=1,
        )
        GroupMember.objects.create(
            class_section=section,
            group=group,
            enrollment=enroll_leader,
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        GroupMember.objects.create(
            class_section=section,
            group=group,
            enrollment=enroll_member,
            role="MEMBER",
            status="ACTIVE",
            joined_at=joined_at,
        )

        project_a = Project.objects.create(
            identifier=f"SA{tag.upper()}",
            name=f"Dự án Bảo mật A ({tag})",
            description="Dự án cô lập phục vụ kiểm thử E2E bảo mật.",
            classroom_group_id=str(group.id),
            class_id=str(section.id),
            group_source_version=1,
            current_task_sequence=1,
        )
        GroupProjectLink.objects.create(
            class_section=section,
            group=group,
            project_id=project_a.id,
        )
        ProjectMember.objects.create(
            project=project_a,
            user_id=leader.id,
            role="LEADER",
            status="ACTIVE",
            joined_at=joined_at,
        )
        ProjectMember.objects.create(
            project=project_a,
            user_id=member.id,
            role="MEMBER",
            status="ACTIVE",
            joined_at=joined_at,
        )

        state_specs = [
            ("backlog", "Backlog", "backlog", "#64748B", 1000.0, "BACKLOG", False),
            ("todo", "To Do", "to-do", "#94A3B8", 2000.0, "UNSTARTED", True),
            ("in_progress", "In Progress", "in-progress", "#F59E0B", 3000.0, "STARTED", False),
            ("done", "Done", "done", "#22C55E", 4000.0, "COMPLETED", False),
        ]
        states = {
            key: State.objects.create(
                project=project_a,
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
            project=project_a,
            name=f"Sprint Bảo mật ({tag})",
            goal="Sprint phục vụ kiểm thử bảo mật E2E",
            status=Sprint.Status.ACTIVE,
            start_date=today - timedelta(days=2),
            end_date=today + timedelta(days=12),
            started_at=now - timedelta(days=2),
        )

        xss_title = f'Kiểm thử XSS ({tag}) <script>window.__xss=1</script><img src=x onerror="window.__xss=1">'
        xss_task = Task.objects.create(
            project=project_a,
            sequence_id=1,
            state=states["todo"],
            title=xss_title,
            description_html=(
                '<script>window.__xss=1</script><img src=x onerror="window.__xss=1">Mô tả an toàn'
            ),
            description_stripped="Mô tả an toàn",
            priority="HIGH",
            story_points=3,
            due_date=today + timedelta(days=2),
            sort_order=10000.0,
            created_by_user_id=leader.id,
        )
        TaskAssignment.objects.create(task=xss_task, user_id=member.id)
        SprintTask.objects.create(
            sprint=sprint,
            task=xss_task,
            added_at=now - timedelta(days=1),
            scope_change_reason="Khởi tạo Sprint kiểm thử XSS",
        )
        Comment.objects.create(
            project=None,
            task=xss_task,
            user_id=leader.id,
            content_html='<img src=x onerror="window.__xss=1">Bình luận kiểm thử XSS',
            content_stripped='<img src=x onerror="window.__xss=1">Bình luận kiểm thử XSS',
        )

        payload = {
            "tag": tag,
            "password": run_password,
            "section_id": str(section.id),
            "section_name": section.name,
            "project_a_id": str(project_a.id),
            "project_a_name": project_a.name,
            "project_a_identifier": project_a.identifier,
            "xss_task_key": f"{project_a.identifier}-{xss_task.sequence_id}",
            "xss_task_title": xss_task.title,
            "leader_email": leader.email,
            "leader_name": _full_name(leader),
            "member_email": member.email,
            "member_name": _full_name(member),
            "outsider_email": outsider.email,
            "outsider_name": _full_name(outsider),
            "teacher_email": teacher.email,
            "teacher_name": _full_name(teacher),
        }

    print(ENV_START_MARKER)
    print(json.dumps(payload, ensure_ascii=False))
    print(ENV_END_MARKER)


main()
