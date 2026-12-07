"""Seed isolated Classroom topology for the Project & Work Management tests.

Run inside the core-service container (local Docker only):
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell

The seed creates people and Classroom facts only. It never creates a Project, State, Sprint, Task,
Comment or any other Work record: those are the behaviors under test and tests create them through
the public API so every assertion covers the real write path.

Topology (every name carries a random tag so reruns never collide):

- ``main`` section (OPEN, taught by ``teacher``): group with ``leader`` (LEADER), ``member`` and
  ``member_b`` (MEMBER) and ``ex_member`` (REMOVED). ``outsider`` is enrolled without a group.
- ``stranger`` has no enrollment; ``teacher_other`` teaches no class; ``admin`` is SYSTEM_ADMIN.

No teardown: each run adds users and classes. Tests must assert only on ids they created.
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
from apps.groups.models import GroupMember, StudyGroup

ENV_START_MARKER = "__UTASK_WORK_ENV_START__"
ENV_END_MARKER = "__UTASK_WORK_ENV_END__"


def _user(prefix, tag, password, *, role="STUDENT", first, last):
    email = f"btl.work.{prefix}.{tag}@utask.local"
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


def _section(course, code, name, today, *, status):
    return ClassSection.objects.create(
        course=course,
        code=code,
        name=name,
        term="2026-2",
        starts_on=today - timedelta(days=14),
        ends_on=today + timedelta(days=90),
        status=status,
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )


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
            "leader": _user("leader", tag, password, first="Trưởng Nhóm", last="Nguyễn"),
            "member": _user("member", tag, password, first="Thành Viên Được Giao", last="Trần"),
            "member_b": _user("memberb", tag, password, first="Thành Viên Chưa Giao", last="Lê"),
            "ex_member": _user("exmember", tag, password, first="Đã Bị Loại", last="Phạm"),
            "outsider": _user("outsider", tag, password, first="Ngoài Nhóm", last="Võ"),
            "stranger": _user("stranger", tag, password, first="Lạ Mặt", last="Đặng"),
            "teacher": _user(
                "teacher", tag, password, role="TEACHER", first="Phụ Trách", last="TS."
            ),
            "teacher_other": _user(
                "teacherother", tag, password, role="TEACHER", first="Không Phụ Trách", last="TS."
            ),
            "admin": _user(
                "admin", tag, password, role="SYSTEM_ADMIN", first="Quản Trị", last="Admin"
            ),
        }
        course = Course.objects.create(code=f"WK_{tag.upper()}", name=f"Môn quản lý dự án ({tag})")

        def build_group(label, *, status="OPEN", with_ex_member=False, with_outsider=False):
            section = _section(
                course, f"WK{label}_{tag.upper()}", f"Lớp {label} ({tag})", today, status=status
            )
            ClassTeacher.objects.create(
                class_section=section, user_id=u["teacher"].id, role="PRIMARY"
            )

            def enroll(key):
                return Enrollment.objects.create(
                    class_section=section, user_id=u[key].id, status="ACTIVE", source="SELF"
                )

            group = StudyGroup.objects.create(
                class_section=section,
                name=f"Nhóm {label} {tag.upper()}",
                status="ACTIVE",
                is_recruiting=False,
                invite_code_hash=code_hash(f"WK{label}{tag.upper()}"),
                invite_expires_at=now + timedelta(days=7),
                source_version=1,
            )
            for key, role in (("leader", "LEADER"), ("member", "MEMBER"), ("member_b", "MEMBER")):
                GroupMember.objects.create(
                    class_section=section,
                    group=group,
                    enrollment=enroll(key),
                    role=role,
                    status="ACTIVE",
                    joined_at=now - timedelta(days=2),
                )
            if with_ex_member:
                GroupMember.objects.create(
                    class_section=section,
                    group=group,
                    enrollment=enroll("ex_member"),
                    role="MEMBER",
                    status="REMOVED",
                    joined_at=now - timedelta(days=3),
                    left_at=now - timedelta(days=1),
                )
            if with_outsider:
                enroll("outsider")
            return {"class_id": str(section.id), "group_id": str(group.id)}

        main_group = build_group("M", with_ex_member=True, with_outsider=True)

    payload = {
        "tag": tag,
        "password": password,
        "main": main_group,
        "users": {key: {"id": str(user.id), "email": user.email} for key, user in u.items()},
    }
    print(ENV_START_MARKER)
    print(json.dumps(payload, ensure_ascii=True))
    print(ENV_END_MARKER)


main()
