"""US3-01/02: Core xác minh, phân quyền và áp dụng nguyên tử plan qua adapter AI."""

from uuid import uuid4

import pytest

from apps.activities.models import WorkActivity
from apps.messaging.models import IdempotencyRecord, OutboxEvent
from apps.tasks.models import Task

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

DIGEST = "c" * 64


def _register_plan(scope, chat_plans, **extra):
    plan_id = uuid4()
    actions = [
        {
            "action_id": "root",
            "type": "create_task",
            "fields": {
                "type": "TASK",
                "title": "Thiết kế hệ thống",
                "description_html": "<p>Thiết kế chức năng</p>",
                "acceptance_criteria": "Có tài liệu thiết kế",
                "priority": "HIGH",
                "story_points": 5,
                "due_date": scope.task.due_date.isoformat(),
                "assignee_ids": [str(scope.member.pk)],
            },
        },
        {
            "action_id": "child",
            "type": "create_task",
            "depends_on": ["root"],
            "fields": {
                "type": "SUBTASK",
                "title": "Thiết kế schema",
                "acceptance_criteria": "Có ERD",
                "parent": {"action_id": "root"},
                "assignee_ids": [str(scope.member.pk)],
            },
        },
    ]
    chat_plans.register(
        plan_id=plan_id,
        project_id=scope.project.pk,
        digest=DIGEST,
        **{"actions": actions, **extra},
    )
    return {"plan_id": str(plan_id), "version": 1, "digest": DIGEST}


@pytest.mark.case_id("TC_US3_02_009", "TC_US3_02_012")
def test_leader_applies_verified_plan_with_receipt_provenance_and_outbox(work_story, chat_plans):
    scope = work_story
    payload = _register_plan(scope, chat_plans)
    before_count = Task.objects.filter(project=scope.project).count()
    scope.project.refresh_from_db()
    before_revision = scope.project.board_revision
    response = scope.clients["leader"].post(
        scope.apply_url, payload, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4())
    )
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["applied_count"] == 2
    assert data["plan_id"] == payload["plan_id"]
    assert data["digest"] == DIGEST
    assert data["board_revision"] > before_revision
    assert Task.objects.filter(project=scope.project).count() == before_count + 2
    resources = {row["action_id"]: row["resource_id"] for row in data["results"]}
    root = Task.objects.get(pk=resources["root"])
    child = Task.objects.get(pk=resources["child"])
    assert root.source == "AI_BACKLOG"
    assert root.type == "TASK"
    assert root.story_points == 5
    assert root.priority == "HIGH"
    assert root.due_date == scope.task.due_date
    assert root.assignments.get().user_id == scope.member.pk
    assert child.source == "AI_DECOMPOSED"
    assert child.type == "SUBTASK"
    assert child.parent_id == root.pk
    for task, action_id in ((root, "root"), (child, "child")):
        assert task.project_id == scope.project.pk
        assert task.ai_proposal_id == payload["plan_id"]
        assert task.ai_local_id == action_id
        assert task.ai_revision == "1"
        assert task.ai_payload_hash == DIGEST
        assert WorkActivity.objects.filter(
            task=task, verb="created", actor_user_id=scope.leader.pk
        ).exists()
        assert OutboxEvent.objects.filter(
            aggregate_id=str(task.pk), event_type="task.created"
        ).exists()
    receipt = scope.clients["leader"].get(
        f"/api/work/projects/{scope.project.pk}/chat-plans/{payload['plan_id']}/receipt/"
    )
    assert receipt.status_code == 200
    assert receipt.json()["data"] == data
    assert len(chat_plans.calls) == 1
    assert chat_plans.calls[0]["project_id"] == scope.project.pk


@pytest.mark.case_id("TC_US3_01_007", "TC_US3_02_011")
@pytest.mark.parametrize(
    ("actor", "status", "code"),
    [
        ("member", 403, "LEADER_PERMISSION_REQUIRED"),
        ("teacher", 403, "TEACHER_MUTATION_RESTRICTED"),
        ("outsider", 404, "RESOURCE_NOT_FOUND"),
    ],
)
def test_only_leader_can_apply_create_task_plan(work_story, chat_plans, actor, status, code):
    """Member không có đường phân rã qua AI; không đánh dấu happy-path giả."""
    payload = _register_plan(work_story, chat_plans)
    before_count = Task.objects.filter(project=work_story.project).count()
    response = work_story.clients[actor].post(
        work_story.apply_url, payload, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4())
    )
    assert response.status_code == status, response.content
    assert response.json()["error"]["code"] == code
    assert Task.objects.filter(project=work_story.project).count() == before_count
    assert not Task.objects.filter(ai_proposal_id=payload["plan_id"]).exists()
    assert not IdempotencyRecord.objects.filter(ai_proposal_id=payload["plan_id"]).exists()


@pytest.mark.case_id("TC_US3_02_013", "TC_US3_02_014")
def test_plan_http_replay_and_fresh_key_cannot_duplicate_tasks(work_story, chat_plans):
    scope = work_story
    payload = _register_plan(scope, chat_plans)
    headers = {"HTTP_IDEMPOTENCY_KEY": str(uuid4())}
    first = scope.clients["leader"].post(scope.apply_url, payload, format="json", **headers)
    assert first.status_code == 200, first.content
    before_count = Task.objects.filter(project=scope.project).count()
    before_events = OutboxEvent.objects.filter(partition_key=str(scope.project.pk)).count()
    before_history = WorkActivity.objects.filter(scope_project=scope.project).count()
    replay = scope.clients["leader"].post(scope.apply_url, payload, format="json", **headers)
    assert replay.status_code == 200
    assert replay.json()["data"] == first.json()["data"]
    conflict = scope.clients["leader"].post(
        scope.apply_url, payload, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4())
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "AI_OPERATION_CONFLICT"
    assert Task.objects.filter(project=scope.project).count() == before_count
    assert OutboxEvent.objects.filter(partition_key=str(scope.project.pk)).count() == before_events
    assert WorkActivity.objects.filter(scope_project=scope.project).count() == before_history
    assert len(chat_plans.calls) == 1


@pytest.mark.case_id("TC_US3_02_015")
@pytest.mark.parametrize("mismatch", ["version", "digest"])
def test_changed_plan_version_or_digest_cannot_create_tasks(work_story, chat_plans, mismatch):
    payload = _register_plan(work_story, chat_plans, version=2)
    if mismatch == "digest":
        payload.update(version=2, digest="d" * 64)
    before_count = Task.objects.filter(project=work_story.project).count()
    response = work_story.clients["leader"].post(
        work_story.apply_url, payload, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4())
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PLAN_MISMATCH"
    assert Task.objects.filter(project=work_story.project).count() == before_count
    assert not IdempotencyRecord.objects.filter(ai_proposal_id=payload["plan_id"]).exists()


@pytest.mark.case_id("TC_US3_02_009")
def test_invalid_later_action_rolls_back_prior_task_activity_outbox_and_receipt(
    work_story, chat_plans
):
    scope = work_story
    payload = _register_plan(
        scope,
        chat_plans,
        actions=[
            {"action_id": "valid", "type": "create_task", "fields": {"title": "Hợp lệ"}},
            {
                "action_id": "invalid",
                "type": "create_task",
                "fields": {
                    "title": "Giao sai người",
                    "assignee_ids": [str(scope.outsider.pk)],
                },
            },
        ],
    )
    before_count = Task.objects.filter(project=scope.project).count()
    before_history = WorkActivity.objects.filter(scope_project=scope.project).count()
    before_events = OutboxEvent.objects.filter(partition_key=str(scope.project.pk)).count()
    scope.project.refresh_from_db()
    before_revision = scope.project.board_revision
    response = scope.clients["leader"].post(
        scope.apply_url, payload, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4())
    )
    assert response.status_code == 422, response.content
    assert response.json()["error"]["code"] == "MEMBER_NOT_ACTIVE"
    assert Task.objects.filter(project=scope.project).count() == before_count
    assert not Task.objects.filter(ai_proposal_id=payload["plan_id"]).exists()
    assert not IdempotencyRecord.objects.filter(ai_proposal_id=payload["plan_id"]).exists()
    assert WorkActivity.objects.filter(scope_project=scope.project).count() == before_history
    assert OutboxEvent.objects.filter(partition_key=str(scope.project.pk)).count() == before_events
    scope.project.refresh_from_db()
    assert scope.project.board_revision == before_revision
