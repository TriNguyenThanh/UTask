"""Seed isolated fixtures for the role and authorization browser/API tests.

Run inside the core-service container (local Docker only):
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell

Topology (every name carries a random tag so reruns never collide):

- Class S1 (teacher ``teacher``): groups GA (project PA) and an ungrouped student.
- Class S2 (taught by ``mixed``, who is also a STUDENT enrolled in S1): group GB (project PB).
- ``dual`` is LEADER of PA and MEMBER of PB. ``leader_b`` is LEADER of PB.
- ``member_a`` is MEMBER of PA. ``outsider`` is enrolled in S1 without a group.
- ``stranger`` is a STUDENT with no enrollment. ``teacher_other`` is a TEACHER with no class.
- ``admin`` has SYSTEM_ADMIN only.

No teardown: each run adds users/classes. SYSTEM_ADMIN scope lists accumulate, so tests must never
assert absolute counts on admin-scope lists; assert only on tagged ids.
"""

import json
import secrets
from datetime import timedelta
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import GlobalRole, User, UserGlobalRole
from apps.accounts.roles import ROLE_SEEDS
from apps.courses.access_codes import code_hash
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.projects.models import Project, ProjectMember, State
from apps.tasks.models import Task

ENV_START_MARKER = "__UTASK_AUTHZ_ENV_START__"
ENV_END_MARKER = "__UTASK_AUTHZ_ENV_END__"


def _user(prefix, tag, password, *, role="STUDENT", first, last):
    email = f"btl.authz.{prefix}.{tag}@utask.local"
    user = User.objects.create_user(
        email=email,
        password=password,
        first_name=first,
        last_name=last,
        global_role_code=role,
        profile_fields={},
    )
    user.profile.display_name = f"{last} {first}".strip()
    user.profile.save(update_fields=["display_name"])
    EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
    return user


def _section(course, code, name, today):
    return ClassSection.objects.create(
        course=course,
        code=code,
        name=name,
        term="2026-2",
        starts_on=today - timedelta(days=14),
        ends_on=today + timedelta(days=90),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )


def _group_with_project(section, tag, label, members, now):
    """members: list of (user, enrollment, role). Returns (group, project, task)."""
    group = StudyGroup.objects.create(
        class_section=section,
        name=f"Nhóm {label} {tag.upper()}",
        status="ACTIVE",
        is_recruiting=False,
        invite_code_hash=code_hash(f"AZ{label}{tag.upper()}"),
        invite_expires_at=now + timedelta(days=7),
        source_version=1,
    )
    for _user_obj, enrollment, role in members:
        GroupMember.objects.create(
            class_section=section,
            group=group,
            enrollment=enrollment,
            role=role,
            status="ACTIVE",
            joined_at=now - timedelta(days=2),
        )
    project = Project.objects.create(
        identifier=f"A{label}{tag.upper()}",
        name=f"Dự án {label} {tag.upper()}",
        description="Dự án kiểm thử phân quyền.",
        target_goals="Kiểm thử quyền.",
        tech_stack={},
        classroom_group_id=str(group.id),
        class_id=str(section.id),
        group_source_version=1,
        current_task_sequence=1,
    )
    GroupProjectLink.objects.create(class_section=section, group=group, project_id=project.id)
    state = State.objects.create(
        project=project,
        name="Cần làm",
        slug="todo",
        color="#64748B",
        sequence=1000.0,
        group="UNSTARTED",
        is_default=True,
    )
    for user_obj, _enrollment, role in members:
        ProjectMember.objects.create(
            project=project,
            user_id=user_obj.id,
            role=role,
            status="ACTIVE",
            joined_at=now - timedelta(days=2),
        )
    task = Task.objects.create(
        project=project,
        sequence_id=1,
        state=state,
        title=f"Công việc {label} {tag}",
        description_stripped="Công việc kiểm thử phân quyền.",
        created_by_user_id=members[0][0].id,
    )
    return group, project, task


def main():
    tag = uuid4().hex[:6]
    password = f"Utk!{secrets.token_hex(8)}aA9"
    now = timezone.now()
    today = now.date()

    with transaction.atomic():
        for code, name, description in ROLE_SEEDS:
            GlobalRole.objects.get_or_create(
                code=code, defaults={"name": name, "description": description}
            )
        u = {
            "dual": _user("dual", tag, password, first="Hai Vai", last="Nguyễn"),
            "member_a": _user("membera", tag, password, first="Thành Viên A", last="Trần"),
            "leader_b": _user("leaderb", tag, password, first="Trưởng B", last="Lê"),
            "outsider": _user("outsider", tag, password, first="Ngoài Nhóm", last="Phạm"),
            "stranger": _user("stranger", tag, password, first="Lạ Mặt", last="Võ"),
            "teacher": _user(
                "teacher", tag, password, role="TEACHER", first="Giảng Viên", last="TS."
            ),
            "teacher_other": _user(
                "teacherother", tag, password, role="TEACHER", first="Giảng Viên Khác", last="TS."
            ),
            "mixed": _user("mixed", tag, password, first="Vừa Dạy Vừa Học", last="Đặng"),
            "admin": _user(
                "admin", tag, password, role="SYSTEM_ADMIN", first="Quản Trị", last="Admin"
            ),
        }
        UserGlobalRole.objects.get_or_create(
            user=u["mixed"], role=GlobalRole.objects.get(code="TEACHER")
        )

        course = Course.objects.create(code=f"AZ_{tag.upper()}", name=f"Môn phân quyền ({tag})")
        s1 = _section(course, f"AZ1_{tag.upper()}", f"Lớp S1 ({tag})", today)
        s2 = _section(course, f"AZ2_{tag.upper()}", f"Lớp S2 ({tag})", today)
        ClassTeacher.objects.create(class_section=s1, user_id=u["teacher"].id, role="PRIMARY")
        ClassTeacher.objects.create(class_section=s2, user_id=u["mixed"].id, role="PRIMARY")

        def enroll(section, key):
            return Enrollment.objects.create(
                class_section=section, user_id=u[key].id, status="ACTIVE", source="SELF"
            )

        e1 = {key: enroll(s1, key) for key in ("dual", "member_a", "outsider", "mixed")}
        e2 = {key: enroll(s2, key) for key in ("dual", "leader_b")}

        ga, pa, task_a = _group_with_project(
            s1,
            tag,
            "A",
            [(u["dual"], e1["dual"], "LEADER"), (u["member_a"], e1["member_a"], "MEMBER")],
            now,
        )
        gb, pb, task_b = _group_with_project(
            s2,
            tag,
            "B",
            [(u["leader_b"], e2["leader_b"], "LEADER"), (u["dual"], e2["dual"], "MEMBER")],
            now,
        )

    payload = {
        "tag": tag,
        "password": password,
        "class_s1": str(s1.id),
        "class_s2": str(s2.id),
        "project_a": str(pa.id),
        "project_b": str(pb.id),
        "group_a": str(ga.id),
        "group_b": str(gb.id),
        "task_a": str(task_a.id),
        "task_b": str(task_b.id),
        "users": {key: {"id": str(user.id), "email": user.email} for key, user in u.items()},
    }
    print(ENV_START_MARKER)
    print(json.dumps(payload, ensure_ascii=True))
    print(ENV_END_MARKER)


main()
