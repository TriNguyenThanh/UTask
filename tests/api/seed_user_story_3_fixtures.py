"""Tạo dữ liệu US3 cô lập trong Core qua manage.py shell, không sửa dữ liệu có sẵn.

Các snapshot GitHub chỉ là tiền điều kiện kiểm thử Core; không phải bằng chứng
đã kết nối Integration/GitHub. Không tạo credential hay truy cập DB dịch vụ khác.
"""

from __future__ import annotations

import json
import secrets
from datetime import timedelta
from uuid import uuid4

from allauth.account.models import EmailAddress
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import GlobalRole, User
from apps.accounts.roles import ROLE_SEEDS
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.integrations.models import GitHubConnectionOperation, TaskGitHubLink
from apps.projects.models import Project, ProjectMember, State
from apps.tasks.models import Task, TaskAssignment

ENV_START_MARKER = "__UTASK_US3_POSTMAN_ENV_START__"
ENV_END_MARKER = "__UTASK_US3_POSTMAN_ENV_END__"


def main() -> None:
    """Seed nguyên tử từng lần chạy với tài khoản đã xác minh email và mã riêng."""
    tag = uuid4().hex[:6].upper()
    password = f"Utk!{secrets.token_hex(8)}aA9"
    now = timezone.now()
    due_date = now.date() + timedelta(days=14)
    values = {
        "base_url": "http://localhost:8080",
        "password": password,
        "run_tag": tag,
        "connection_enabled": str(settings.WORK_GITHUB_CONNECTION_ENABLED).lower(),
        "unknown_uuid": str(uuid4()),
        "subtask_key": str(uuid4()),
        "provider_enabled": "false",
    }
    with transaction.atomic():
        for code, name, description in ROLE_SEEDS:
            GlobalRole.objects.get_or_create(
                code=code, defaults={"name": name, "description": description}
            )
        users = {}
        for key in ("leader", "member", "unassigned", "teacher", "outsider"):
            user = User.objects.create_user(
                email=f"us3.api.{key}.{tag.lower()}@utask.local",
                username=f"us3_{key}_{tag.lower()}",
                password=password,
                first_name="US3",
                last_name=key,
                global_role_code="TEACHER" if key == "teacher" else "STUDENT",
                account_status="ACTIVE",
            )
            EmailAddress.objects.create(user=user, email=user.email, verified=True, primary=True)
            users[key] = user
            values.update({f"{key}_id": str(user.id), f"{key}_email": user.email})
        course = Course.objects.create(
            created_by_id=users["teacher"].id,
            code=f"US3_{tag}",
            name=f"Kiểm thử API User Story 3 ({tag})",
        )
        projects = {}
        states = {}
        for index, key in enumerate(("main", "links", "disconnected", "pending", "stale")):
            section = ClassSection.objects.create(
                course=course,
                code=f"US3_{tag}_{index}",
                name=f"Lớp US3 {key} ({tag})",
                term="2026-2",
                starts_on=now.date() - timedelta(days=7),
                ends_on=now.date() + timedelta(days=90),
                status="OPEN",
                grouping_phase="FORMING",
                group_min_size=1,
                group_max_size=5,
            )
            ClassTeacher.objects.create(
                class_section=section, user_id=users["teacher"].id, role="PRIMARY"
            )
            group = StudyGroup.objects.create(
                class_section=section, name=f"Nhóm US3 {key} ({tag})", status="ACTIVE"
            )
            project = Project.objects.create(
                identifier=f"U{index}{tag}",
                name=f"US3 API {key} ({tag})",
                description="Dữ liệu kiểm thử API cô lập, không dùng làm dự án thật.",
                target_goals="Kiểm tra hợp đồng và quyền truy cập.",
                end_date=due_date,
                classroom_group_id=str(group.id),
                class_id=str(section.id),
                group_source_version=1,
                current_task_sequence=6 if key == "main" else 1,
                github_repo_id="999"
                if key == "stale"
                else "123456"
                if key in {"links", "pending"}
                else None,
                github_repo_owner="us3-fixture" if key in {"links", "pending", "stale"} else None,
                github_repo_name="api-contract" if key in {"links", "pending", "stale"} else None,
                github_default_branch="main" if key in {"links", "pending", "stale"} else None,
                github_connection_status="CONNECTED"
                if key in {"links", "pending", "stale"}
                else None,
                github_connection_generation=2
                if key == "stale"
                else 1
                if key in {"links", "pending"}
                else 0,
                github_connection_version=1 if key in {"links", "pending", "stale"} else None,
                github_synced_at=now if key in {"links", "pending", "stale"} else None,
            )
            GroupProjectLink.objects.create(
                class_section=section, group=group, project_id=project.id
            )
            for member_key in ("leader", "member", "unassigned"):
                role = "LEADER" if member_key == "leader" else "MEMBER"
                enrollment = Enrollment.objects.create(
                    class_section=section,
                    user_id=users[member_key].id,
                    status="ACTIVE",
                    source="SELF",
                )
                GroupMember.objects.create(
                    class_section=section,
                    group=group,
                    enrollment=enrollment,
                    role=role,
                    status="ACTIVE",
                    joined_at=now - timedelta(days=3),
                )
                ProjectMember.objects.create(
                    project=project,
                    user_id=users[member_key].id,
                    role=role,
                    status="ACTIVE",
                    joined_at=now - timedelta(days=3),
                )
            states[key] = {}
            for number, (state_key, state_group) in enumerate(
                (
                    ("todo", "UNSTARTED"),
                    ("started", "STARTED"),
                    ("done", "COMPLETED"),
                    ("cancelled", "CANCELLED"),
                ),
                start=1,
            ):
                states[key][state_key] = State.objects.create(
                    project=project,
                    name=state_key,
                    slug=state_key,
                    group=state_group,
                    color="#64748B",
                    sequence=number * 1000,
                    is_default=state_key == "todo",
                )
            projects[key] = project
            values[f"{key}_project_id"] = str(project.id)
        tasks = {}
        specs = (
            ("blocked", "main", 1, "started", None),
            ("leader", "main", 2, "todo", None),
            ("done", "main", 3, "done", None),
            ("cancelled", "main", 4, "cancelled", None),
            ("parent", "main", 5, "started", None),
            ("subtask", "main", 6, "todo", "parent"),
            ("links", "links", 1, "started", None),
            ("disconnected", "disconnected", 1, "started", None),
            ("pending", "pending", 1, "started", None),
            ("stale", "stale", 1, "started", None),
        )
        for key, project_key, sequence, state_key, parent_key in specs:
            task = Task.objects.create(
                project=projects[project_key],
                sequence_id=sequence,
                state=states[project_key][state_key],
                title=f"US3 {key} ({tag})",
                description_html="<p>Tiền điều kiện kiểm thử US3.</p>",
                acceptance_criteria="Giữ đúng quyền và dữ liệu nghiệp vụ.",
                due_date=due_date,
                created_by_user_id=users["leader"].id,
                sort_order=sequence * 10000,
                type="SUBTASK" if parent_key else "TASK",
                parent=tasks[parent_key] if parent_key else None,
                completed_at=now if state_key == "done" else None,
            )
            TaskAssignment.objects.create(task=task, user_id=users["member"].id)
            tasks[key] = task
            values[f"{key}_task_id"] = str(task.id)
        values["parent_state_id"] = str(states["main"]["started"].id)
        values["parent_due_date"] = due_date.isoformat()
        values["blocked_state_id"] = str(states["main"]["started"].id)
        # NEW chưa tới lịch phục hồi: không để worker gọi provider cho snapshot seed.
        GitHubConnectionOperation.objects.create(
            project=projects["pending"],
            operation_id=f"us3-pending-{tag}",
            actor_user_id=users["leader"].id,
            action="CONNECT",
            state="NEW",
            payload_hash="0" * 64,
            request_body={},
            next_attempt_at=now + timedelta(days=365),
        )
        for key, verified, confirmed, project_key, repo, generation in (
            ("verified", True, False, "links", "123456", 1),
            ("unverified", False, False, "links", "123456", 1),
            ("unlink", True, True, "links", "123456", 1),
            ("historical", True, False, "stale", "123456", 1),
        ):
            link = TaskGitHubLink.objects.create(
                task=tasks[project_key],
                github_repo_id=repo,
                connection_generation=generation,
                source_version=1,
                link_type="BRANCH",
                github_ref_id=f"fixture/{key}-{tag}",
                github_url=f"https://github.com/us3-fixture/api-contract/tree/fixture/{key}-{tag}",
                is_verified=verified,
                confirmation_status="CONFIRMED" if confirmed else "PENDING",
                confirmed_by_user_id=users["leader"].id if confirmed else None,
                confirmed_at=now if confirmed else None,
                created_by_user_id=users["leader"].id,
                synced_at=now,
            )
            values[f"{key}_link_id"] = str(link.id)
    environment = {
        "id": str(uuid4()),
        "name": f"UTask User Story 3 ({tag})",
        "values": [
            {"key": key, "value": str(value), "type": "default", "enabled": True}
            for key, value in values.items()
        ],
        "_postman_variable_scope": "environment",
    }
    print(ENV_START_MARKER)
    print(json.dumps(environment, ensure_ascii=False))
    print(ENV_END_MARKER)


if __name__ in {"__main__", "django.core.management.commands.shell"}:
    main()
