"""US3-03: quyền ghi, khóa phiên bản, lịch sử và outbox của cờ trở ngại."""

import json

import pytest
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.activities.models import WorkActivity
from apps.messaging.models import OutboxEvent
from apps.projects.models import State
from apps.tasks.models import Task

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.mark.case_id("TC_US3_03_001", "TC_US3_03_011", "TC_US3_03_012", "TC_US3_03_013")
def test_member_blocks_then_unblocks_with_actor_timestamp_and_outbox(work_story):
    client = work_story.clients["member"]
    state_id = work_story.task.state_id
    started_at = timezone.now()
    reason = "Chờ tài liệu API từ nhóm tích hợp"
    blocked = client.patch(
        work_story.task_url + "block/",
        {"expected_version": 1, "blocked_reason": reason},
        format="json",
    )
    assert blocked.status_code == 200, blocked.content
    data = blocked.json()["data"]
    assert data["is_blocked"] is True
    assert data["blocked_reason"] == reason
    assert data["version"] == 2
    assert data["state_id"] == str(state_id)
    work_story.task.refresh_from_db()
    assert work_story.task.is_blocked is True
    assert work_story.task.blocked_reason == reason
    assert work_story.task.state_id == state_id

    unblocked = client.patch(
        work_story.task_url + "unblock/", {"expected_version": 2}, format="json"
    )
    assert unblocked.status_code == 200, unblocked.content
    data = unblocked.json()["data"]
    assert data["is_blocked"] is False
    assert data["blocked_reason"] is None
    assert data["version"] == 3
    work_story.task.refresh_from_db()
    assert work_story.task.is_blocked is False
    assert work_story.task.blocked_reason is None
    assert work_story.task.state_id == state_id

    history = client.get(work_story.task_url + "activities/")
    assert history.status_code == 200, history.content
    changes = [row for row in history.json()["data"] if row["field"] == "is_blocked"]
    assert len(changes) == 2
    assert {json.loads(row["new_value"]) for row in changes} == {True, False}
    for row in changes:
        assert row["actor_user_id"] == str(work_story.member.pk)
        assert started_at <= parse_datetime(row["created_at"]) <= timezone.now()
    events = OutboxEvent.objects.filter(
        aggregate_type="task",
        aggregate_id=str(work_story.task.pk),
        event_type__in=["task.blocked", "task.unblocked"],
    )
    assert set(events.values_list("event_type", flat=True)) == {"task.blocked", "task.unblocked"}
    assert events.count() == 2


@pytest.mark.case_id("TC_US3_03_002")
def test_leader_can_block_task_assigned_to_another_member(work_story):
    response = work_story.clients["leader"].patch(
        work_story.task_url + "block/",
        {"expected_version": 1, "blocked_reason": "Thiếu tài khoản môi trường thử nghiệm"},
        format="json",
    )
    assert response.status_code == 200, response.content
    assert response.json()["data"]["is_blocked"] is True
    assert WorkActivity.objects.filter(
        task=work_story.task, field="is_blocked", actor_user_id=work_story.leader.pk
    ).exists()


@pytest.mark.case_id("TC_US3_03_003", "TC_US3_03_004")
@pytest.mark.parametrize("action", ["block", "unblock"])
@pytest.mark.parametrize(
    ("actor", "status", "code"),
    [
        ("unassigned", 403, "PERMISSION_DENIED"),
        ("outsider", 404, "RESOURCE_NOT_FOUND"),
        ("teacher", 403, "TEACHER_MUTATION_RESTRICTED"),
    ],
)
def test_blocking_permission_matrix_preserves_task(work_story, actor, status, code, action):
    if action == "unblock":
        Task.objects.filter(pk=work_story.task.pk).update(
            is_blocked=True, blocked_reason="Chờ hỗ trợ"
        )
    payload = {"expected_version": 1}
    if action == "block":
        payload["blocked_reason"] = "Chờ hỗ trợ"
    before_history = WorkActivity.objects.filter(task=work_story.task).count()
    before_events = OutboxEvent.objects.filter(aggregate_id=str(work_story.task.pk)).count()
    response = work_story.clients[actor].patch(
        work_story.task_url + action + "/", payload, format="json"
    )
    assert response.status_code == status, response.content
    assert response.json()["error"]["code"] == code
    work_story.task.refresh_from_db()
    assert work_story.task.version == 1
    assert work_story.task.is_blocked is (action == "unblock")
    assert work_story.task.blocked_reason == ("Chờ hỗ trợ" if action == "unblock" else None)
    assert WorkActivity.objects.filter(task=work_story.task).count() == before_history
    assert OutboxEvent.objects.filter(aggregate_id=str(work_story.task.pk)).count() == before_events


@pytest.mark.case_id("TC_US3_03_005")
@pytest.mark.parametrize(
    "reason_payload",
    [
        {},
        {"blocked_reason": ""},
        {"blocked_reason": "   "},
        {"blocked_reason": "\t"},
        {"blocked_reason": None},
    ],
)
def test_blank_or_missing_reason_has_no_side_effects(work_story, reason_payload):
    before_history = WorkActivity.objects.filter(task=work_story.task).count()
    response = work_story.clients["member"].patch(
        work_story.task_url + "block/",
        {"expected_version": 1, **reason_payload},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    work_story.task.refresh_from_db()
    assert work_story.task.is_blocked is False
    assert work_story.task.blocked_reason is None
    assert work_story.task.version == 1
    assert WorkActivity.objects.filter(task=work_story.task).count() == before_history
    assert not OutboxEvent.objects.filter(
        aggregate_id=str(work_story.task.pk), event_type="task.blocked"
    ).exists()


@pytest.mark.case_id("TC_US3_03_007")
@pytest.mark.parametrize(
    ("action", "extra"),
    [
        ("block", {"blocked_reason": "Chờ hỗ trợ", "is_blocked": False}),
        ("unblock", {"blocked_reason": "Không được gửi lý do ở đây"}),
    ],
)
def test_wrong_endpoint_fields_are_rejected(work_story, action, extra):
    response = work_story.clients["member"].patch(
        work_story.task_url + action + "/",
        {"expected_version": 1, **extra},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    work_story.task.refresh_from_db()
    assert work_story.task.version == 1
    assert work_story.task.is_blocked is False


@pytest.mark.case_id("TC_US3_03_008")
@pytest.mark.parametrize("action", ["block", "unblock"])
def test_stale_version_does_not_overwrite_existing_reason(work_story, action):
    client = work_story.clients["member"]
    first = client.patch(
        work_story.task_url + "block/",
        {"expected_version": 1, "blocked_reason": "Lý do hiện tại"},
        format="json",
    )
    assert first.status_code == 200, first.content
    before_history = WorkActivity.objects.filter(task=work_story.task).count()
    payload = {"expected_version": 1}
    if action == "block":
        payload["blocked_reason"] = "Lý do cũ bị gửi chậm"
    response = client.patch(work_story.task_url + action + "/", payload, format="json")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "VERSION_CONFLICT"
    work_story.task.refresh_from_db()
    assert work_story.task.version == 2
    assert work_story.task.is_blocked is True
    assert work_story.task.blocked_reason == "Lý do hiện tại"
    assert WorkActivity.objects.filter(task=work_story.task).count() == before_history


@pytest.mark.case_id("TC_US3_03_009")
@pytest.mark.parametrize("group", ["COMPLETED", "CANCELLED"])
def test_terminal_task_cannot_be_blocked(work_story, group):
    state = work_story.states.get(group) or State.objects.create(
        project=work_story.project,
        name=f"Kết thúc {group}",
        slug=group.lower(),
        color="#777777",
        sequence=99.0,
        group=group,
    )
    completed = timezone.now() if group == "COMPLETED" else None
    Task.objects.filter(pk=work_story.task.pk).update(state=state, completed_at=completed)
    response = work_story.clients["member"].patch(
        work_story.task_url + "block/",
        {"expected_version": 1, "blocked_reason": "Không còn được đánh dấu"},
        format="json",
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_OPERATION"
    work_story.task.refresh_from_db()
    assert work_story.task.is_blocked is False
    assert work_story.task.version == 1


@pytest.mark.case_id("TC_US3_03_010")
@pytest.mark.parametrize("actor", ["unassigned", "teacher"])
def test_project_readers_can_see_blocked_reason(work_story, actor):
    blocked = work_story.clients["member"].patch(
        work_story.task_url + "block/",
        {"expected_version": 1, "blocked_reason": "Chờ tài liệu API"},
        format="json",
    )
    assert blocked.status_code == 200, blocked.content
    response = work_story.clients[actor].get(work_story.task_url)
    assert response.status_code == 200, response.content
    assert response.json()["data"]["is_blocked"] is True
    assert response.json()["data"]["blocked_reason"] == "Chờ tài liệu API"
    work_story.task.refresh_from_db()
    assert work_story.task.version == 2
