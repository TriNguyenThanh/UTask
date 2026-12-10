"""US3-01: context thật và đường tạo subtask thủ công được Backend cho phép."""

from uuid import uuid4

import pytest

from apps.tasks.models import Task, TaskRelation

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.mark.case_id("TC_US3_01_003")
def test_parent_context_contains_description_criteria_and_incoming_dependency(
    work_story, task_context_headers
):
    blocker = Task.objects.create(
        project=work_story.project,
        state=work_story.states["STARTED"],
        sequence_id=99,
        title="Chuẩn bị dữ liệu đầu vào",
        created_by_user_id=work_story.leader.pk,
    )
    TaskRelation.objects.create(
        task=blocker,
        related_task=work_story.task,
        relation_type="BLOCKS",
    )
    before = Task.objects.filter(project=work_story.project).count()
    response = work_story.clients["member"].get(
        f"/api/v1/internal/ai/targets/project/{work_story.project.pk}/contexts/task",
        {"task_id": str(work_story.task.pk)},
        **task_context_headers,
    )
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["project_id"] == str(work_story.project.pk)
    assert data["description"] == work_story.task.description_stripped
    assert data["acceptance_criteria"] == work_story.task.acceptance_criteria
    assert data["dependencies"] == [str(blocker.pk)]
    assert response.headers["Cache-Control"] == "no-store"
    assert Task.objects.filter(project=work_story.project).count() == before


@pytest.mark.case_id("TC_US3_01_004")
def test_task_context_without_task_id_is_rejected(work_story, task_context_headers):
    response = work_story.clients["member"].get(
        f"/api/v1/internal/ai/targets/project/{work_story.project.pk}/contexts/task",
        **task_context_headers,
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.case_id("TC_US3_01_008", "TC_US3_01_012")
def test_assigned_member_creates_manual_subtask_without_changing_parent(work_story):
    before_state = work_story.task.state_id
    before_version = work_story.task.version
    response = work_story.clients["member"].post(
        work_story.task_url + "subtasks/",
        {"title": "Viết unit test", "acceptance_criteria": "Đạt 90% nhánh"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == 201, response.content
    data = response.json()["data"]
    assert data["type"] == "SUBTASK"
    assert data["parent_id"] == str(work_story.task.pk)
    assert data["project_id"] == str(work_story.project.pk)
    assert data["source"] == "MANUAL"
    assert data["assignee_ids"] == [str(work_story.member.pk)]
    assert data["due_date"] == work_story.task.due_date.isoformat()
    assert data["acceptance_criteria"] == "Đạt 90% nhánh"
    child = Task.objects.get(pk=data["id"])
    assert child.parent_id == work_story.task.pk
    assert child.assignments.get().user_id == work_story.member.pk
    assert child.due_date == work_story.task.due_date
    work_story.task.refresh_from_db()
    assert work_story.task.state_id == before_state
    assert work_story.task.version == before_version
    assert work_story.task.completed_at is None


@pytest.mark.case_id("TC_US3_01_009")
@pytest.mark.parametrize(
    "extra",
    [
        {"assignee_ids": []},
        {"story_points": 5},
        {"story_points": None},
        {"due_date": "2027-01-01"},
        {"due_date": None},
    ],
)
def test_member_cannot_supply_coordination_fields(work_story, extra):
    response = work_story.clients["member"].post(
        work_story.task_url + "subtasks/",
        {"title": "Không được điều phối", **extra},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "LEADER_PERMISSION_REQUIRED"
    assert not Task.objects.filter(parent=work_story.task).exists()


@pytest.mark.case_id("TC_US3_01_011")
def test_subtask_cannot_have_another_subtask(work_story):
    child = work_story.clients["member"].post(
        work_story.task_url + "subtasks/",
        {"title": "Subtask cấp một"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert child.status_code == 201, child.content
    child_id = child.json()["data"]["id"]
    response = work_story.clients["member"].post(
        f"/api/work/tasks/{child_id}/subtasks/",
        {"title": "Subtask cấp hai"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert not Task.objects.filter(parent_id=child_id).exists()
    assert Task.objects.filter(parent=work_story.task).count() == 1


@pytest.mark.case_id("TC_US3_01_013")
def test_subtask_replay_and_reused_key_preserve_single_child(work_story):
    headers = {"HTTP_IDEMPOTENCY_KEY": str(uuid4())}
    payload = {"title": "Viết unit test", "acceptance_criteria": "Đạt 90% nhánh"}
    client = work_story.clients["member"]
    first = client.post(work_story.task_url + "subtasks/", payload, format="json", **headers)
    assert first.status_code == 201, first.content
    replay = client.post(work_story.task_url + "subtasks/", payload, format="json", **headers)
    assert replay.status_code == 201
    assert replay.json()["data"] == first.json()["data"]
    changed = client.post(
        work_story.task_url + "subtasks/",
        {**payload, "title": "Nội dung khác"},
        format="json",
        **headers,
    )
    assert changed.status_code == 422
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_PAYLOAD"
    assert Task.objects.filter(parent=work_story.task).count() == 1
