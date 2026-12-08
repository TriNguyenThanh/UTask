"""Exercise the development seed against real PostgreSQL guards and Core APIs."""

import json
import runpy
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from allauth.account.models import EmailAddress
from django.apps import apps
from django.contrib.auth.password_validation import validate_password
from django.contrib.sites.models import Site
from django.core.management.base import CommandError
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import (
    AuditLog,
    GlobalRole,
    User,
    UserGlobalRole,
    UserProfile,
    UserSession,
)
from apps.activities.models import ClassroomActivity, WorkActivity
from apps.courses.models import ClassSection, Course, Enrollment
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.messaging.models import ConsumedEvent, IdempotencyRecord, OutboxEvent
from apps.projects.metrics import metric_totals
from apps.projects.models import Project, ProjectMember, State
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task, TaskRelation
from apps.tasks.queries.my_work import business_today

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

MOCK_DATA = Path(__file__).resolve().parents[5] / "mock-data"
SEED_SCRIPT = MOCK_DATA / "seed_core.py"
SEED_MODULE = runpy.run_path(str(SEED_SCRIPT))
PASSWORD = SEED_MODULE["DEFAULT_PASSWORD"]


@pytest.fixture
def seed_loader():
    return SEED_MODULE["seed_core"]


@pytest.fixture
def seeded_clients(seed_loader):
    seed_loader()
    clients = {}
    for user in User.objects.all():
        client = APIClient()
        response = client.post(
            "/api/auth/login", {"email": user.email, "password": PASSWORD}, format="json"
        )
        assert response.status_code == 200, response.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['data']['access']}")
        clients[user.username.removeprefix("mock.")] = client
    return clients


def test_seed_creates_complete_identity_classroom_work_dataset(seed_loader):
    site = Site.objects.get(pk=1)
    site_values = (site.domain, site.name)
    result = seed_loader()
    data = json.loads((MOCK_DATA / "core.json").read_text())
    assert result == {"users": 8, "objects": len(data["objects"])}
    assert GlobalRole.objects.count() == 3
    assert (
        User.objects.count() == UserProfile.objects.count() == UserGlobalRole.objects.count() == 8
    )
    assert EmailAddress.objects.filter(primary=True, verified=True).count() == 8
    for user in User.objects.all():
        assert user.check_password(PASSWORD)
        validate_password(PASSWORD, user=user)
    site.refresh_from_db()
    actual_site_values = (site.domain, site.name)
    assert actual_site_values == site_values
    for model, count in Counter(row["model"] for row in data["objects"]).items():
        assert apps.get_model(model).objects.count() == count

    project = Project.objects.get(identifier="BOOK")
    assert project.name == "Thư viện trực tuyến"
    assert Project.objects.get(identifier="EVENT").name == "Cổng đăng ký sự kiện sinh viên"
    assert StudyGroup.objects.count() == 2
    assert ClassSection.objects.count() == 2
    project_teams = []
    group_teams = []
    for row in Project.objects.all():
        link = GroupProjectLink.objects.get(project_id=row.pk)
        assert str(link.group_id) == row.classroom_group_id
        assert str(link.class_section_id) == row.class_id
        assert link.group.source_version == row.group_source_version
        assert row.states.filter(is_default=True).count() == 1
        assert row.members.filter(role="LEADER", status="ACTIVE").count() == 1
        group_users = set(
            link.group.members.filter(status="ACTIVE").values_list("enrollment__user_id", flat=True)
        )
        assert (
            set(row.members.filter(status="ACTIVE").values_list("user_id", flat=True))
            == group_users
        )
        project_teams.append(set(row.members.values_list("user_id", flat=True)))
        group_teams.append(set(link.group.members.values_list("enrollment__user_id", flat=True)))
        assert row.current_task_sequence == row.tasks.count()
        assert set(row.tasks.values_list("sequence_id", flat=True)) == set(
            range(1, row.current_task_sequence + 1)
        )
    assert project_teams[0].isdisjoint(project_teams[1])
    assert group_teams[0].isdisjoint(group_teams[1])
    assert Enrollment.objects.values("user_id").distinct().count() == Enrollment.objects.count()
    assert GroupMember.objects.count() == ProjectMember.objects.count() == 6
    for task in Task.objects.select_related("state", "parent", "epic"):
        assert task.state.project_id == task.project_id
        assert task.epic.project_id == task.project_id
        assert ProjectMember.objects.filter(
            project_id=task.project_id, user_id=task.created_by_user_id, status="ACTIVE"
        ).exists()
        if task.parent_id:
            assert task.parent.project_id == task.project_id
        for membership in task.sprint_history.select_related("sprint"):
            assert membership.sprint.project_id == task.project_id
        for assignment in task.assignments.all():
            assert ProjectMember.objects.filter(
                project_id=task.project_id, user_id=assignment.user_id, status="ACTIVE"
            ).exists()
    assert Task.objects.count() == 37
    assert not Task.objects.filter(is_blocked=True).exists()
    assert not Task.objects.filter(blocked_reason__isnull=False).exists()
    assert not TaskRelation.objects.exists()
    assert not Task.objects.filter(state__group="CANCELLED").exists()
    assert Course.objects.get().created_by_id == User.objects.get(username="mock.teacher").pk
    assert Enrollment.objects.count() == 6
    assert GroupMember.objects.filter(role="LEADER", status="ACTIVE").count() == 2
    assert ProjectMember.objects.filter(role="LEADER", status="ACTIVE").count() == 2
    assert State.objects.filter(is_default=True).count() == 2
    assert project.current_task_sequence == 25
    assert set(project.tasks.values_list("sequence_id", flat=True)) == set(range(1, 26))
    assert (
        not Task.objects.exclude(state__group="COMPLETED")
        .filter(completed_at__isnull=False)
        .exists()
    )
    assert not Task.objects.filter(state__group="COMPLETED", completed_at__isnull=True).exists()
    closed = Sprint.objects.get(status="COMPLETED")
    history = SprintTask.objects.filter(sprint=closed)
    assert history.count() == 4
    assert not history.exclude(end_reason="CLOSED").exists()
    snapshot = closed.closure_snapshot
    first_cut = datetime.fromisoformat(snapshot["daily_burndown"]["days"][0]["observed_at"])
    assert not Task.objects.filter(
        sprint_history__sprint=closed, completed_at__gt=first_cut
    ).exists()
    totals = metric_totals(Task.objects.filter(sprint_history__sprint=closed), date(2026, 11, 28))
    actual_totals = {**totals, "completion_percent": str(totals["completion_percent"])}
    assert actual_totals == snapshot["totals"]
    assert {row["task_id"] for row in snapshot["task_facts"]} == {
        str(row.task_id) for row in history
    }
    connection.check_constraints()
    for model in (
        UserSession,
        AuditLog,
        OutboxEvent,
        IdempotencyRecord,
        ConsumedEvent,
        ClassroomActivity,
        WorkActivity,
    ):
        assert model.objects.count() == 0


def test_seed_users_login_scope_and_next_task_sequence(seeded_clients):
    project = Project.objects.get(identifier="BOOK")
    clients = seeded_clients
    project_url = f"/api/work/projects/{project.pk}/"
    event_project = Project.objects.get(identifier="EVENT")
    event_url = f"/api/work/projects/{event_project.pk}/"
    for username, own_project, own_url, foreign_url in (
        ("minh", project, project_url, event_url),
        ("nam.backend", project, project_url, event_url),
        ("nam.frontend", project, project_url, event_url),
        ("linh", project, project_url, event_url),
        ("huy", event_project, event_url, project_url),
        ("mai", event_project, event_url, project_url),
    ):
        client = clients[username]
        assert client.get(own_url).status_code == 200
        assert client.get(foreign_url).status_code == 404
        projects = client.get("/api/work/projects/")
        assert projects.status_code == 200
        assert {row["id"] for row in projects.json()["data"]} == {str(own_project.pk)}
        groups = client.get("/api/classroom/groups/")
        assert groups.status_code == 200
        assert {row["id"] for row in groups.json()["data"]} == {own_project.classroom_group_id}
    section = ClassSection.objects.get(pk=project.class_id)
    assert clients["teacher"].get(f"/api/classroom/classes/{section.pk}/").status_code == 200
    event_section = ClassSection.objects.get(pk=event_project.class_id)
    assert clients["teacher"].get(f"/api/classroom/classes/{event_section.pk}/").status_code == 200
    for row, url, username, next_sequence in (
        (project, project_url, "minh", 26),
        (event_project, event_url, "huy", 13),
    ):
        response = clients[username].post(
            f"{url}tasks/",
            {
                "title": "Công việc tạo sau khi nạp dữ liệu mẫu",
                "due_date": business_today().isoformat(),
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        )
        assert response.status_code == 201, response.content
        assert response.json()["data"]["sequence_id"] == next_sequence
        row.refresh_from_db()
        assert row.current_task_sequence == next_sequence


def test_seed_ai_context_rejects_foreign_projects_and_resource_ids(seeded_clients, settings):
    settings.AI_WORK_SERVICE_KEY = "test-seed-ai-work-service-key-00000000"
    headers = {"HTTP_X_SERVICE_KEY": settings.AI_WORK_SERVICE_KEY}
    projects = {row.identifier: row for row in Project.objects.all()}
    for username, own_identifier, foreign_identifier in (
        ("minh", "BOOK", "EVENT"),
        ("nam.backend", "BOOK", "EVENT"),
        ("nam.frontend", "BOOK", "EVENT"),
        ("linh", "BOOK", "EVENT"),
        ("huy", "EVENT", "BOOK"),
        ("mai", "EVENT", "BOOK"),
    ):
        client = seeded_clients[username]
        own = projects[own_identifier]
        foreign = projects[foreign_identifier]
        own_prefix = f"/api/v1/internal/ai/targets/project/{own.pk}"
        foreign_prefix = f"/api/v1/internal/ai/targets/project/{foreign.pk}"
        body = {"action": "ai.analyze", "intent": "chat_context"}
        assert (
            client.post(own_prefix + "/authorize", body, format="json", **headers).status_code
            == 200
        )
        assert (
            client.post(foreign_prefix + "/authorize", body, format="json", **headers).status_code
            == 404
        )
        own_task = own.tasks.order_by("sequence_id").first()
        foreign_task = foreign.tasks.order_by("sequence_id").first()
        own_sprint = own.sprints.get(status="ACTIVE")
        foreign_sprint = foreign.sprints.get(status="ACTIVE")
        for domain, own_params, foreign_params in (
            ("project", {}, {}),
            ("tasks", {}, {}),
            ("team", {}, {}),
            ("sprints", {}, {}),
            ("progress", {}, {}),
            ("permissions", {}, {}),
            ("task", {"task_id": str(own_task.pk)}, {"task_id": str(foreign_task.pk)}),
            ("sprint", {"sprint_id": str(own_sprint.pk)}, {"sprint_id": str(foreign_sprint.pk)}),
            ("comments", {"task_id": str(own_task.pk)}, {"task_id": str(foreign_task.pk)}),
        ):
            allowed = client.get(own_prefix + "/contexts/" + domain, own_params, **headers)
            assert allowed.status_code == 200, (username, domain, allowed.content)
            assert allowed.json()["data"]["project_id"] == str(own.pk)
            denied = client.get(foreign_prefix + "/contexts/" + domain, foreign_params, **headers)
            assert denied.status_code == 404, (username, domain, denied.content)
            assert denied.json()["data"] is None
            assert denied.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
            assert foreign.name not in denied.content.decode()
            assert foreign_task.title not in denied.content.decode()
        for domain, params in (
            ("task", {"task_id": str(foreign_task.pk)}),
            ("comments", {"task_id": str(foreign_task.pk)}),
            ("sprint", {"sprint_id": str(foreign_sprint.pk)}),
            ("progress", {"sprint_id": str(foreign_sprint.pk)}),
            ("tasks", {"sprint_id": str(foreign_sprint.pk)}),
        ):
            denied = client.get(own_prefix + "/contexts/" + domain, params, **headers)
            assert denied.status_code == 404, (username, domain, denied.content)
            assert denied.json()["data"] is None
            assert denied.json()["error"]["code"] == "RESOURCE_NOT_FOUND"


def test_seed_repeat_preserves_existing_data(seed_loader):
    seed_loader(PASSWORD)
    project = Project.objects.get(identifier="BOOK")
    project.name = "Tên đã được người dùng chỉnh sửa"
    project.save(update_fields=["name"])
    with pytest.raises(CommandError, match="hoàn tác"):
        seed_loader("AnotherDevelopment123!")
    project.refresh_from_db()
    assert project.name == "Tên đã được người dùng chỉnh sửa"
    assert User.objects.count() == 8
    assert all(user.check_password(PASSWORD) for user in User.objects.all())


def test_seed_deferred_class_scope_failure_rolls_back_all_rows(seed_loader, tmp_path):
    data = json.loads((MOCK_DATA / "core.json").read_text())
    section = next(row for row in data["objects"] if row["model"] == "courses.classsection")
    other_section = {
        **section,
        "pk": str(uuid4()),
        "fields": {**section["fields"], "code": "OTHER"},
    }
    data["objects"].insert(data["objects"].index(section) + 1, other_section)
    member = next(row for row in data["objects"] if row["model"] == "groups.groupmember")
    member["fields"]["class_section"] = other_section["pk"]
    path = tmp_path / "core.json"
    path.write_text(json.dumps(data))
    with pytest.raises(CommandError, match="hoàn tác"):
        seed_loader(PASSWORD, path)
    assert User.objects.count() == UserProfile.objects.count() == EmailAddress.objects.count() == 0
    assert Project.objects.count() == Course.objects.count() == Task.objects.count() == 0


@pytest.mark.parametrize("module", ["config.settings.production", "config.settings.base"])
def test_seed_rejects_non_development_settings(seed_loader, settings, module):
    settings.SETTINGS_MODULE = module
    with pytest.raises(CommandError, match="development hoặc test"):
        seed_loader()
    assert User.objects.count() == 0


def test_seed_entrypoint_assigns_default_password_without_prompt(capsys):
    module = runpy.run_path(str(SEED_SCRIPT), run_name="__main__")
    password = module["DEFAULT_PASSWORD"]
    captured = capsys.readouterr()
    assert f"Mật khẩu mặc định: {password}" in captured.out
    assert User.objects.count() == 8
    assert all(user.check_password(password) for user in User.objects.all())


def test_seed_default_password_is_fresh_for_each_execution():
    other = runpy.run_path(str(SEED_SCRIPT))["DEFAULT_PASSWORD"]
    assert other != PASSWORD
    assert len(other) >= 32
    validate_password(other)


def test_seed_default_password_meets_policy_when_random_part_has_only_lowercase(monkeypatch):
    monkeypatch.setattr("secrets.token_urlsafe", lambda _size: "x" * 43)
    password = runpy.run_path(str(SEED_SCRIPT))["DEFAULT_PASSWORD"]
    assert password.startswith("x" * 43)
    validate_password(password)


def test_seed_accepts_explicit_password(seed_loader):
    password = runpy.run_path(str(SEED_SCRIPT))["DEFAULT_PASSWORD"]
    seed_loader(password=password)
    assert all(user.check_password(password) for user in User.objects.all())


@pytest.mark.parametrize("bad_password", [None, "", "weak"])
def test_seed_rejects_invalid_password(seed_loader, bad_password):
    with pytest.raises(CommandError, match="chính sách"):
        seed_loader(bad_password)
    assert User.objects.count() == 0
