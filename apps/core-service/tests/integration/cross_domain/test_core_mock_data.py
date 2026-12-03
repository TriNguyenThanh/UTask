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
from apps.groups.models import GroupMember, GroupProjectLink
from apps.messaging.models import ConsumedEvent, IdempotencyRecord, OutboxEvent
from apps.projects.metrics import metric_totals
from apps.projects.models import Project, ProjectMember, State
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

MOCK_DATA = Path(__file__).resolve().parents[5] / "mock-data"
SEED_SCRIPT = MOCK_DATA / "seed_core.py"
PASSWORD = runpy.run_path(str(SEED_SCRIPT))["DEFAULT_PASSWORD"]


@pytest.fixture
def seed_loader():
    return runpy.run_path(str(SEED_SCRIPT))["seed_core"]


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
    assert (site.domain, site.name) == site_values
    for model, count in Counter(row["model"] for row in data["objects"]).items():
        assert apps.get_model(model).objects.count() == count

    project = Project.objects.get()
    chat = json.loads((MOCK_DATA / "chat.json").read_text())
    assert str(project.pk) == chat["project"]["id"]
    for task in chat["tasks"]:
        row = Task.objects.get(pk=task["id"])
        assert str(row.state_id) == task["state_id"]
        assert row.type == task["type"]
        assert (str(row.parent_id) if row.parent_id else None) == task["parent_id"]
        membership = row.sprint_history.filter(ended_at__isnull=True).first()
        sprint_status = next(
            (s["status"] for s in chat["sprints"] if s["id"] == task["sprint_id"]), None
        )
        if task["sprint_id"] and sprint_status != "COMPLETED":
            assert str(membership.sprint_id) == task["sprint_id"]
        else:
            assert membership is None
    link = GroupProjectLink.objects.get(project_id=project.pk)
    assert str(link.group_id) == project.classroom_group_id
    assert str(link.class_section_id) == project.class_id
    assert Course.objects.get().created_by_id == User.objects.get(username="mock.teacher").pk
    assert Enrollment.objects.count() == 6
    assert GroupMember.objects.filter(role="LEADER", status="ACTIVE").count() == 1
    assert ProjectMember.objects.filter(role="LEADER", status="ACTIVE").count() == 1
    assert State.objects.filter(is_default=True).count() == 1
    assert project.current_task_sequence == 25
    assert set(Task.objects.values_list("sequence_id", flat=True)) == set(range(1, 26))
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
    assert {**totals, "completion_percent": str(totals["completion_percent"])} == snapshot["totals"]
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


def test_seed_users_login_scope_and_next_task_sequence(seed_loader):
    seed_loader()
    project = Project.objects.get()
    clients = {}
    for username in ("minh", "teacher", "huy", "mai", "admin"):
        user = User.objects.get(username=f"mock.{username}")
        client = APIClient()
        response = client.post(
            "/api/auth/login", {"email": user.email, "password": PASSWORD}, format="json"
        )
        assert response.status_code == 200, response.content
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['data']['access']}")
        clients[username] = client
    project_url = f"/api/work/projects/{project.pk}/"
    assert clients["minh"].get(project_url).status_code == 200
    assert clients["huy"].get(project_url).status_code == 404
    assert clients["mai"].get(project_url).status_code == 404
    section = ClassSection.objects.get()
    assert clients["teacher"].get(f"/api/classroom/classes/{section.pk}/").status_code == 200
    response = clients["minh"].post(
        f"{project_url}tasks/",
        {"title": "Công việc tạo sau khi nạp dữ liệu mẫu"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == 201, response.content
    assert response.json()["data"]["sequence_id"] == 26
    project.refresh_from_db()
    assert project.current_task_sequence == 26


def test_seed_repeat_preserves_existing_data(seed_loader):
    seed_loader(PASSWORD)
    project = Project.objects.get()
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
    runpy.run_path(str(SEED_SCRIPT), run_name="__main__")
    captured = capsys.readouterr()
    assert f"Mật khẩu mặc định: {PASSWORD}" in captured.out
    assert User.objects.count() == 8
    assert all(user.check_password(PASSWORD) for user in User.objects.all())


@pytest.mark.parametrize("bad_password", [None, "", "weak"])
def test_seed_rejects_invalid_password(seed_loader, bad_password):
    with pytest.raises(CommandError, match="chính sách"):
        seed_loader(bad_password)
    assert User.objects.count() == 0
