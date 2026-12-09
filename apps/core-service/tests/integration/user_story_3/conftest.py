"""Dữ liệu lớp/nhóm thật; chỉ giả lập biên dịch vụ AI và Integration."""

import hashlib
from dataclasses import dataclass
from datetime import timedelta
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User, UserSession
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, StudyGroup
from apps.projects.models import Project, State
from apps.tasks.models import Task
from apps.tasks.queries.my_work import business_today
from tests.fixtures.ai_plans import FakeChatPlans
from tests.fixtures.integration import FakeIntegration


@dataclass
class WorkStoryScope:
    leader: User
    member: User
    unassigned: User
    teacher: User
    outsider: User
    project: Project
    task: Task
    states: dict[str, State]
    clients: dict[str, APIClient]

    @property
    def task_url(self):
        return f"/api/work/tasks/{self.task.pk}/"

    @property
    def repository_url(self):
        return f"/api/work/projects/{self.project.pk}/github/repository/"

    @property
    def apply_url(self):
        return f"/api/work/projects/{self.project.pk}/chat-plans/apply/"


@pytest.fixture
def session_client():
    """Cấp token phiên theo đúng claim session_id/token_family mà xác thực đang dùng."""

    def _client(user):
        refresh = FamilyRefreshToken.for_user(user)
        session_id, family = uuid4(), uuid4()
        refresh["session_id"] = str(session_id)
        refresh["token_family"] = str(family)
        refresh["family_exp"] = refresh["exp"]
        UserSession.objects.create(
            id=session_id,
            user=user,
            token_family=family,
            refresh_token_hash=hashlib.sha256(str(refresh).encode()).hexdigest(),
            refresh_jti=refresh["jti"],
            ip_address="127.0.0.1",
            user_agent="pytest-user-story-3",
            expires_at=token_expiry(refresh),
        )
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
        client.user = user
        return client

    return _client


@pytest.fixture
def work_story(make_user, session_client):
    """Tạo dự án qua API để giữ đồng bộ quyền Classroom và Work như luồng thật."""
    teacher = make_user(roles=("TEACHER",), first_name="Lan")
    students = {
        role: make_user(student_id=f"SV{uuid4().hex[:8].upper()}")
        for role in ("leader", "member", "unassigned", "outsider")
    }
    users = {**students, "teacher": teacher}
    clients = {role: session_client(user) for role, user in users.items()}
    today = business_today()
    course = Course.objects.create(
        created_by_id=teacher.pk,
        code=f"C{uuid4().hex[:6].upper()}",
        name="Kiểm thử luồng công việc",
    )
    section = ClassSection.objects.create(
        course=course,
        code=f"CL{uuid4().hex[:6].upper()}",
        name="Lớp kiểm thử tích hợp",
        term="2026-2027-1",
        starts_on=today - timedelta(days=7),
        ends_on=today + timedelta(days=90),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=6,
    )
    ClassTeacher.objects.create(
        class_section=section, user_id=teacher.pk, role="PRIMARY", status="ACTIVE"
    )
    group = StudyGroup.objects.create(
        class_section=section, name="Nhóm kiểm thử", status="ACTIVE", source_version=1
    )
    for role in ("leader", "member", "unassigned"):
        enrollment = Enrollment.objects.create(
            class_section=section,
            user_id=students[role].pk,
            status="ACTIVE",
            source="TEACHER",
        )
        GroupMember.objects.create(
            class_section=section,
            group=group,
            enrollment=enrollment,
            role="LEADER" if role == "leader" else "MEMBER",
            status="ACTIVE",
        )
    created = clients["leader"].post(
        "/api/work/projects/",
        {
            "identifier": f"U{uuid4().hex[:5].upper()}",
            "name": "Dự án kiểm thử User Story 3",
            "description": "Xây dựng hệ thống quản lý công việc",
            "target_goals": "Theo dõi công việc và thay đổi mã nguồn",
            "tech_stack": {"backend": "Django"},
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=60)).isoformat(),
            "classroom_group_id": str(group.pk),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert created.status_code == 201, created.content
    project = Project.objects.get(pk=created.json()["data"]["id"])
    states = {state.group: state for state in State.objects.filter(project=project)}
    created_task = clients["leader"].post(
        f"/api/work/projects/{project.pk}/tasks/",
        {
            "title": "Tích hợp chức năng quản lý công việc",
            "description_html": "<p>Mô tả công việc cha</p>",
            "acceptance_criteria": "Lưu và đọc được dữ liệu",
            "due_date": (today + timedelta(days=10)).isoformat(),
            "state_id": str(states["STARTED"].pk),
            "assignee_ids": [str(students["member"].pk)],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert created_task.status_code == 201, created_task.content
    return WorkStoryScope(
        **users,
        project=project,
        task=Task.objects.get(pk=created_task.json()["data"]["id"]),
        states=states,
        clients=clients,
    )


@pytest.fixture
def connected_story(work_story):
    """Chỉ dựng snapshot đã kết nối cho các ca tập trung vào liên kết công việc."""
    Project.objects.filter(pk=work_story.project.pk).update(
        github_connection_status="CONNECTED",
        github_repo_id="123456",
        github_repo_owner="utask-team",
        github_repo_name="demo-repo",
        github_default_branch="main",
        github_connection_generation=1,
        github_connection_version=2,
        github_synced_at=timezone.now(),
    )
    work_story.project.refresh_from_db()
    return work_story


@pytest.fixture
def integration_service(settings):
    """Giữ service/ORM thật, chặn mọi cuộc gọi ra Integration tại adapter boundary."""
    settings.WORK_GITHUB_CONNECTION_ENABLED = True
    FakeIntegration.reset()
    client = MagicMock(wraps=FakeIntegration())
    with (
        patch("apps.integrations.services.links.integration_client", return_value=client),
        patch("apps.integrations.services.operations.integration_client", return_value=client),
    ):
        try:
            yield client
        finally:
            FakeIntegration.reset()


@pytest.fixture
def chat_plans(settings):
    settings.AI_CHAT_PLAN_ADAPTER = "tests.fixtures.ai_plans.FakeChatPlans"
    FakeChatPlans.reset()
    try:
        yield FakeChatPlans
    finally:
        FakeChatPlans.reset()


@pytest.fixture
def task_context_headers(settings):
    settings.AI_WORK_SERVICE_KEY = "a" * 40
    settings.WORK_SERVICE_KEYS = {}
    settings.INTEGRATION_WORK_SERVICE_KEYS = []
    settings.WORK_INTEGRATION_SERVICE_KEY = ""
    return {"HTTP_X_SERVICE_KEY": "a" * 40}
