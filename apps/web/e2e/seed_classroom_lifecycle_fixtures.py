"""Seed accounts only for the classroom and group lifecycle tests.

Run inside the core-service container (local Docker only):
    docker exec -i utask-core-service-1 /app/.venv/bin/python manage.py shell

Only users are created here. Courses, classes, import, groups, topics and locking are driven through
the real API and UI by the tests, so the seed never fakes the behaviour under test.
Every email, student code and name carries a random tag, so reruns never collide.

Accounts (all STUDENT unless noted; students have a student code):
- ``teacher`` TEACHER, ``teacher_other`` TEACHER (never assigned to the test class), ``admin`` SYSTEM_ADMIN.
- ``s1`` ... ``s8`` students with accounts, ready to be imported by e-mail or by student code.
- ``s_late`` student with an account that the tests never import (join attempts without enrollment).
No teardown: each run adds accounts and classes.
"""

import json
import secrets
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.db import transaction

from apps.accounts.models import GlobalRole, User
from apps.accounts.roles import ROLE_SEEDS

ENV_START_MARKER = "__UTASK_LIFECYCLE_ENV_START__"
ENV_END_MARKER = "__UTASK_LIFECYCLE_ENV_END__"

STUDENT_NAMES = {
    "s1": ("Nguyễn", "Ánh"),
    "s2": ("Trần", "Bảo"),
    "s3": ("Lê", "Cường"),
    "s4": ("Phạm", "Đạt"),
    "s5": ("Hoàng", "Giang"),
    "s6": ("Võ", "Hạnh"),
    "s7": ("Đặng", "Khôi"),
    "s8": ("Bùi", "Lan"),
    "s_late": ("Đỗ", "Minh"),
}


def _user(prefix, tag, password, *, role="STUDENT", first, last, student_id=None):
    email = f"btl.life.{prefix}.{tag}@utask.local"
    user = User.objects.create_user(
        email=email,
        password=password,
        first_name=first,
        last_name=last,
        global_role_code=role,
        student_id=student_id,
        profile_fields={},
    )
    user.profile.display_name = f"{last} {first}".strip()
    user.profile.save(update_fields=["display_name"])
    EmailAddress.objects.create(user=user, email=email, verified=True, primary=True)
    return user


def main():
    tag = uuid4().hex[:6]
    password = f"Utk!{secrets.token_hex(8)}aA9"
    with transaction.atomic():
        for code, name, description in ROLE_SEEDS:
            GlobalRole.objects.get_or_create(
                code=code, defaults={"name": name, "description": description}
            )
        users = {
            "teacher": _user(
                "teacher", tag, password, role="TEACHER", first="Giảng Viên", last="TS."
            ),
            "teacher_other": _user(
                "teacherother", tag, password, role="TEACHER", first="Giảng Viên Khác", last="TS."
            ),
            "admin": _user(
                "admin", tag, password, role="SYSTEM_ADMIN", first="Quản Trị", last="Admin"
            ),
        }
        for index, (key, (last, first)) in enumerate(STUDENT_NAMES.items(), start=1):
            users[key] = _user(
                key.replace("_", ""),
                tag,
                password,
                first=first,
                last=last,
                student_id=f"LC{tag.upper()}{index:02d}",
            )
    payload = {
        "tag": tag,
        "password": password,
        "users": {
            key: {"id": str(user.id), "email": user.email, "student_id": user.student_id}
            for key, user in users.items()
        },
    }
    print(ENV_START_MARKER)
    print(json.dumps(payload, ensure_ascii=True))
    print(ENV_END_MARKER)


main()
