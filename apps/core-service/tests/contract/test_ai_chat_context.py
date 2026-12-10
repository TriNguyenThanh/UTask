"""Context hội thoại: phân trang, cô lập dự án, quyền và dữ liệu lọc."""

from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.projects.models import Project, ProjectMember, State
from apps.sprints.models import Sprint
from apps.tasks.models import Task

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture
def context_scope(make_user, make_access_token, settings):
    settings.AI_WORK_SERVICE_KEY = "a" * 40
    settings.WORK_SERVICE_KEYS = {}
    settings.INTEGRATION_WORK_SERVICE_KEYS = []
    settings.WORK_INTEGRATION_SERVICE_KEY = ""
    user = make_user()
    login = APIClient().post(
        "/api/auth/login",
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
        secure=True,
    )
    assert login.status_code == 200
    token = login.json()["data"]["access"]
    session = None
    project = Project.objects.create(
        identifier="CHAT", name="Chat", classroom_group_id=str(uuid4())
    )
    ProjectMember.objects.create(
        project=project, user_id=user.pk, role="LEADER", status="ACTIVE", joined_at=timezone.now()
    )
    state = State.objects.create(
        project=project,
        name="Chờ",
        slug="todo",
        color="#000000",
        group="BACKLOG",
        sequence=1,
        is_default=True,
    )
    task = Task.objects.create(
        project=project,
        state=state,
        title="API token=secretvalue",
        sequence_id=1,
        created_by_user_id=user.pk,
    )
    sprint = Sprint.objects.create(project=project, name="Sprint")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_SERVICE_KEY="a" * 40)
    return client, project, task, sprint, session


@pytest.mark.case_id("TC_US1_02_001")
def test_chat_domains_and_permission_contract(context_scope):
    client, project, task, sprint, _ = context_scope
    prefix = f"/api/v1/internal/ai/targets/project/{project.pk}"
    response = client.post(
        prefix + "/authorize", {"action": "ai.analyze", "intent": "chat_context"}, format="json"
    )
    assert response.status_code == 200
    for domain, query in [
        ("project", {}),
        ("task", {"task_id": str(task.pk)}),
        ("tasks", {}),
        ("sprints", {}),
        ("sprint", {"sprint_id": str(sprint.pk)}),
        ("comments", {"task_id": str(task.pk)}),
        ("team", {}),
        ("progress", {}),
        ("permissions", {}),
    ]:
        response = client.get(prefix + "/contexts/" + domain, query)
        assert response.status_code == 200, (domain, response.content)
        assert response.headers["Cache-Control"] == "no-store"
        body = response.json()
        assert body["domain"] == domain
        assert body["data"]["project_id"] == str(project.pk)
        assert "secretvalue" not in str(body)
        if domain == "permissions":
            assert body["data"]["actor_id"] == str(task.created_by_user_id)
            assert body["data"]["actions"]["create_task"] is True


@pytest.mark.case_id("TC_US1_02_002")
def test_chat_rejects_cross_project_ids_and_invalid_queries(context_scope):
    client, project, _, _, _ = context_scope
    prefix = f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/"
    assert client.get(prefix + "task", {"task_id": str(uuid4())}).status_code == 404
    assert client.get(prefix + "task").status_code == 400
    assert client.get(prefix + "tasks", {"page_size": 51}).status_code == 400
    assert (
        client.get(
            prefix + "tasks", {"due_date_from": "2027-01-01", "due_date_to": "2026-01-01"}
        ).status_code
        == 400
    )
    assert client.get(prefix + "project", {"search": "x"}).status_code == 400


def test_chat_pages_and_revoked_membership(context_scope):
    client, project, task, _, _ = context_scope
    Task.objects.create(
        project=project,
        state=task.state,
        title="Another",
        sequence_id=2,
        created_by_user_id=task.created_by_user_id,
    )
    path = f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/tasks"
    first = client.get(path, {"page_size": 1}).json()["data"]
    second = client.get(path, {"page_size": 1, "page": 2}).json()["data"]
    assert first["total"] == 2
    assert first["has_more"] is True
    assert first["complete"] is False
    assert first["items"][0]["id"] != second["items"][0]["id"]
    ProjectMember.objects.filter(project=project).update(status="LEFT", left_at=timezone.now())
    assert client.get(path).status_code == 404


@pytest.mark.case_id("TC_US1_02_003")
def test_chat_member_and_archived_project_permissions(context_scope):
    client, project, task, _, _ = context_scope
    path = f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/permissions"
    ProjectMember.objects.filter(project=project).update(role="MEMBER")
    data = client.get(path).json()["data"]
    assert data["actions"]["create_task"] is False
    assert data["actions"]["update_task"] is True
    assert data["actions"]["add_comment"] is True
    project.archived_at = timezone.now()
    project.save(update_fields=["archived_at"])
    data = client.get(path).json()["data"]
    assert not any(data["actions"].values())


def test_chat_filters_and_foreign_resource_isolation(context_scope):
    from apps.sprints.models import SprintTask
    from apps.tasks.models import TaskAssignment

    client, project, task, sprint, _ = context_scope
    TaskAssignment.objects.create(task=task, user_id=task.created_by_user_id)
    SprintTask.objects.create(sprint=sprint, task=task, added_at=timezone.now())
    path = f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/tasks"
    response = client.get(
        path,
        {
            "state_id": str(task.state_id),
            "assignee_id": str(task.created_by_user_id),
            "sprint_id": str(sprint.pk),
            "search": "CHAT-1",
        },
    )
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 1
    assert client.get(path, {"search": "OTHER-1"}).json()["data"]["total"] == 0
    task.archived_at = timezone.now()
    task.save(update_fields=["archived_at"])
    sprint_path = f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/sprint"
    assert client.get(sprint_path, {"sprint_id": str(sprint.pk)}).json()["data"]["task_ids"] == []
    task.archived_at = None
    task.save(update_fields=["archived_at"])
    assert client.get(path, {"due_date_from": "2026-01-01"}).json()["data"]["total"] == 0
    foreign = Project.objects.create(
        identifier="OTHER", name="Other", classroom_group_id=str(uuid4())
    )
    foreign_sprint = Sprint.objects.create(project=foreign, name="Foreign")
    assert client.get(path, {"sprint_id": str(foreign_sprint.pk)}).status_code == 404
    assert client.get(path + "?page=1&page=2").status_code == 400
    assert client.get(path, {"unknown": "value"}).status_code == 400


def test_chat_rechecks_live_session(context_scope):
    from apps.accounts.models import UserSession

    client, project, task, _, _ = context_scope
    UserSession.objects.filter(user_id=task.created_by_user_id).update(
        is_revoked=True, revoked_at=timezone.now(), revoked_reason="LOGOUT"
    )
    response = client.get(f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/project")
    assert response.status_code == 401


def test_closed_sprint_progress_preserves_historical_snapshot(context_scope):
    from datetime import timedelta

    client, project, _, _, _ = context_scope
    captured = timezone.now() - timedelta(days=1)
    sprint = Sprint.objects.create(
        project=project,
        name="Đã đóng",
        status="COMPLETED",
        start_date=captured.date(),
        end_date=captured.date(),
        started_at=captured,
        closed_at=captured,
        closure_snapshot={
            "captured_at": captured.isoformat(),
            "cut_project_sequence": 7,
            "totals": {"task_count": 3},
        },
    )
    response = client.get(
        f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/progress",
        {"sprint_id": str(sprint.pk)},
    )
    assert response.status_code == 200
    document = response.json()
    assert document["status"] == "stale"
    assert document["source_version"] == "1:7"
    assert document["data"]["totals"]["task_count"] == 3
    assert document["warning"]


def test_chat_page_byte_limit_requires_smaller_page(context_scope):
    client, project, task, _, _ = context_scope
    task.description_stripped = "Nội dung " * 600
    task.save(update_fields=["description_stripped"])
    for sequence in range(2, 22):
        Task.objects.create(
            project=project,
            state=task.state,
            title=f"Công việc {sequence}",
            sequence_id=sequence,
            created_by_user_id=task.created_by_user_id,
            description_stripped=task.description_stripped,
        )
    path = f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/tasks"
    response = client.get(path)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CONTEXT_TOO_LARGE"
    smaller = client.get(path, {"page_size": 1})
    assert smaller.status_code == 200
    assert smaller.json()["data"]["total"] == 21
    assert smaller.json()["data"]["has_more"] is True
    compact = client.get(path, {"include_details": "false", "page_size": 25})
    assert compact.status_code == 200, compact.content
    compact_data = compact.json()["data"]
    assert compact_data["total"] == 21
    assert len(compact_data["items"]) == 21
    assert all(
        "description" not in item
        and "acceptance_criteria" not in item
        and "dependencies" not in item
        for item in compact_data["items"]
    )
    assert compact_data["items"][0]["code"] == "CHAT-1"


def test_team_context_includes_per_member_task_counts(context_scope):
    from datetime import timedelta

    from apps.tasks.models import TaskAssignment

    client, project, task, _, _ = context_scope
    assignee = task.created_by_user_id
    doing = State.objects.create(
        project=project,
        name="Đang làm",
        slug="doing",
        color="#111111",
        group="STARTED",
        sequence=2,
    )
    done = State.objects.create(
        project=project,
        name="Hoàn thành",
        slug="done",
        color="#222222",
        group="COMPLETED",
        sequence=3,
    )
    today = timezone.now().date()
    blocked = Task.objects.create(
        project=project,
        state=doing,
        title="Task đang làm và bị chặn",
        sequence_id=2,
        created_by_user_id=assignee,
        is_blocked=True,
        blocked_reason="Chờ chốt API",
        due_date=today - timedelta(days=1),
        story_points=5,
    )
    completed = Task.objects.create(
        project=project,
        state=done,
        title="Task đã xong",
        sequence_id=3,
        created_by_user_id=assignee,
        is_blocked=True,
        blocked_reason="Đã tháo gỡ trước khi hoàn thành",
        due_date=today - timedelta(days=2),
        completed_at=timezone.now(),
        story_points=3,
    )
    for row in (task, blocked, completed):
        TaskAssignment.objects.create(task=row, user_id=assignee)

    response = client.get(f"/api/v1/internal/ai/targets/project/{project.pk}/contexts/team")
    assert response.status_code == 200
    member = response.json()["data"]["members"][0]
    assert member["assigned_task_count"] == 3
    assert member["completed_task_count"] == 1
    assert member["in_progress_task_count"] == 1
    assert member["unstarted_task_count"] == 1
    assert member["blocked_task_count"] == 1
    assert member["overdue_task_count"] == 1
    assert member["workload"] == 5
