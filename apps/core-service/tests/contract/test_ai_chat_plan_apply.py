"""Contract and PostgreSQL transactional integration tests for Work AI chat plan apply."""

from __future__ import annotations

from datetime import date, timedelta
from uuid import uuid4

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.activities.models import WorkActivity
from apps.collaboration.models import Comment
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, StudyGroup
from apps.messaging.models import IdempotencyRecord, OutboxEvent
from apps.projects.models import Project, State
from apps.sprints.models import Sprint, SprintTask
from apps.tasks.models import Task
from apps.tasks.services.creation import create_tasks_locked
from tests.fixtures.ai_plans import FakeChatPlans

DIGEST = "c" * 64
ALT_DIGEST = "d" * 64


def _login_client(user) -> APIClient:
    auth_client = APIClient()
    login_reply = auth_client.post(
        "/api/auth/login",
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login_reply.status_code == 200, login_reply.content
    access_token = login_reply.json()["data"]["access"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
    return client


@pytest.fixture
def plan_scope(db, make_user):
    FakeChatPlans.reset()
    with override_settings(AI_CHAT_PLAN_ADAPTER="tests.fixtures.ai_plans.FakeChatPlans"):
        teacher = make_user(email="teacher.ai.plan@utask.edu", roles=("TEACHER",))
        leader = make_user(email="leader.ai.plan@utask.edu", roles=("STUDENT",))
        member = make_user(email="member.ai.plan@utask.edu", roles=("STUDENT",))
        outsider = make_user(email="outsider.ai.plan@utask.edu", roles=("STUDENT",))
        clients = {user.id: _login_client(user) for user in (teacher, leader, member, outsider)}

        today = timezone.localdate()
        course = Course.objects.create(code=f"CS{uuid4().hex[:5].upper()}", name="Cong nghe PM")
        section = ClassSection.objects.create(
            course=course,
            code=f"CLS{uuid4().hex[:6].upper()}",
            name="Lop CNPM-01",
            term="2026-2027-HK1",
            starts_on=today - timedelta(days=7),
            ends_on=today + timedelta(days=90),
            status="OPEN",
            grouping_phase="FORMING",
            group_min_size=1,
            group_max_size=6,
        )
        ClassTeacher.objects.create(
            class_section=section, user_id=teacher.id, role="PRIMARY", status="ACTIVE"
        )
        group = StudyGroup.objects.create(
            class_section=section, name="Nhom 01", status="ACTIVE", source_version=1
        )
        for usr, role in ((leader, "LEADER"), (member, "MEMBER")):
            enrollment = Enrollment.objects.create(
                class_section=section, user_id=usr.id, status="ACTIVE", source="TEACHER"
            )
            GroupMember.objects.create(
                class_section=section,
                group=group,
                enrollment=enrollment,
                role=role,
                status="ACTIVE",
            )

        leader_client = clients[leader.id]
        proj_resp = leader_client.post(
            "/api/work/projects/",
            {
                "identifier": f"A{uuid4().hex[:5].upper()}",
                "name": "Du an AI Plan",
                "description": "Kiem thu AI chat plan",
                "target_goals": "Hoan thanh dung han",
                "tech_stack": {"backend": "Django"},
                "start_date": today.isoformat(),
                "end_date": (today + timedelta(days=60)).isoformat(),
                "classroom_group_id": str(group.id),
            },
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"proj-init-{uuid4().hex}",
        )
        assert proj_resp.status_code == 201, proj_resp.content
        project = Project.objects.get(pk=proj_resp.json()["data"]["id"])

        todo = (
            State.objects.filter(project=project, is_default=True).first()
            or State.objects.filter(project=project, group="BACKLOG").first()
        )
        doing = State.objects.filter(project=project, group="STARTED").first()
        done = State.objects.filter(project=project, group="COMPLETED").first()
        assert todo
        assert doing
        assert done

        active_sprint = Sprint.objects.create(
            project=project,
            name="Sprint 1",
            status="ACTIVE",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 14),
            started_at=timezone.now() - timedelta(days=5),
            sort_order=10000,
        )
        draft_sprint = Sprint.objects.create(
            project=project,
            name="Sprint 2",
            status="DRAFT",
            start_date=date(2026, 12, 15),
            end_date=date(2026, 12, 28),
            sort_order=20000,
        )

        [assigned_task, other_task] = create_tasks_locked(
            project,
            leader,
            [
                {
                    "title": "Xay dung man hinh chat",
                    "description_html": "<p>Mo ta goc</p>",
                    "state_id": todo.id,
                    "due_date": date(2026, 12, 12),
                    "story_points": 5,
                    "assignee_ids": [member.id],
                },
                {
                    "title": "Cong viec thu hai",
                    "state_id": doing.id,
                    "assignee_ids": [leader.id],
                },
            ],
        )
        SprintTask.objects.create(
            sprint=active_sprint,
            task=assigned_task,
            added_at=timezone.now(),
            scope_change_reason="Ke hoach ban dau",
        )
        SprintTask.objects.create(
            sprint=active_sprint,
            task=other_task,
            added_at=timezone.now(),
            scope_change_reason="Ke hoach ban dau",
        )

        yield {
            "teacher": teacher,
            "leader": leader,
            "member": member,
            "outsider": outsider,
            "project": project,
            "states": {"todo": todo, "doing": doing, "done": done},
            "active_sprint": active_sprint,
            "draft_sprint": draft_sprint,
            "assigned_task": assigned_task,
            "other_task": other_task,
            "client_for": lambda user: clients[user.id],
        }
    FakeChatPlans.reset()


def _apply_url(project_id):
    return f"/api/work/projects/{project_id}/chat-plans/apply/"


def _receipt_url(project_id, plan_id):
    return f"/api/work/projects/{project_id}/chat-plans/{plan_id}/receipt/"


@pytest.mark.case_id("TC_US1_02_005", "TC_US1_02_006", "TC_US1_02_009")
def test_apply_chat_plan_executes_all_actions_atomically_and_returns_receipt(plan_scope):
    project = plan_scope["project"]
    leader = plan_scope["leader"]
    member = plan_scope["member"]
    todo = plan_scope["states"]["todo"]
    done = plan_scope["states"]["done"]
    active_sprint = plan_scope["active_sprint"]
    draft_sprint = plan_scope["draft_sprint"]
    assigned_task = plan_scope["assigned_task"]
    plan_id = uuid4()

    # Mimic FastAPI PublicChatPlan JSON serialization (unset optional keys arrive as null)
    # while snapshot.after preserves only keys explicitly changed by the plan.
    actions = [
        {
            "action_id": "new_sprint",
            "depends_on": [],
            "type": "create_sprint",
            "fields": {
                "name": "Sprint 3",
                "goal": "On dinh chat bot",
                "start_date": "2027-01-01",
                "end_date": "2027-01-14",
            },
        },
        {
            "action_id": "close_s1",
            "depends_on": ["new_sprint"],
            "type": "complete_sprint",
            "target": {"kind": "sprint", "sprint_id": str(active_sprint.id), "version": 1},
            "unfinished_tasks": "move",
            "target_sprint": {"action_id": "new_sprint"},
        },
        {
            "action_id": "update_s2",
            "depends_on": [],
            "type": "update_sprint",
            "target": {"kind": "sprint", "sprint_id": str(draft_sprint.id), "version": 1},
            "fields": {
                "name": "Sprint 2 (Moi)",
                "goal": None,
                "start_date": None,
                "end_date": None,
            },
        },
        {
            "action_id": "start_s2",
            "depends_on": ["close_s1", "update_s2"],
            "type": "start_sprint",
            "target": {"kind": "sprint", "sprint_id": str(draft_sprint.id), "version": 1},
        },
        {
            "action_id": "parent_task",
            "depends_on": ["start_s2"],
            "type": "create_task",
            "fields": {
                "title": "Tich hop work verify",
                "description_html": "<p>Noi dung task</p>",
                "acceptance_criteria": "<p>Test pass</p>",
                "type": "TASK",
                "priority": "HIGH",
                "story_points": 8,
                "due_date": "2027-01-10",
                "state_id": str(todo.id),
                "assignee_ids": [str(member.id)],
                "parent": None,
                "sprint": {"action_id": "new_sprint"},
                "scope_change_reason": "Bo sung scope sprint 3",
            },
        },
        {
            "action_id": "subtask_1",
            "depends_on": ["parent_task"],
            "type": "create_task",
            "fields": {
                "title": "Viet test verify",
                "description_html": "",
                "acceptance_criteria": "",
                "type": "SUBTASK",
                "priority": "MEDIUM",
                "story_points": 3,
                "due_date": None,
                "state_id": str(todo.id),
                "assignee_ids": [],
                "parent": {"action_id": "parent_task"},
                "sprint": None,
                "scope_change_reason": "",
            },
        },
        {
            "action_id": "finish_assigned",
            "depends_on": [],
            "type": "update_task",
            "target": {
                "kind": "task",
                "task_id": str(assigned_task.id),
                "version": assigned_task.version,
            },
            "fields": {
                "title": "Hoan tat man hinh chat",
                "description_html": None,
                "acceptance_criteria": None,
                "priority": None,
                "story_points": None,
                "due_date": None,
                "state_id": str(done.id),
                "assignee_ids": None,
                "sprint": None,
                "scope_change_reason": None,
            },
        },
        {
            "action_id": "comment_subtask",
            "depends_on": ["subtask_1"],
            "type": "add_comment",
            "target": {"action_id": "subtask_1"},
            "content_html": "<p>Da khoi tao subtask @member</p>",
            "mentioned_user_ids": [str(member.id)],
        },
        {
            "action_id": "comment_project",
            "depends_on": ["close_s1"],
            "type": "add_comment",
            "target": {"kind": "project", "project_id": str(project.id)},
            "content_html": "<p>Da chot Sprint 1 theo ke hoach.</p>",
            "mentioned_user_ids": [],
        },
    ]
    snapshots = [
        {
            "action_id": "update_s2",
            "before": {"name": "Sprint 2"},
            "after": {"name": "Sprint 2 (Moi)"},
        },
        {
            "action_id": "finish_assigned",
            "before": {
                "title": assigned_task.title,
                "state_id": str(todo.id),
                "due_date": "2026-12-12",
            },
            "after": {
                "title": "Hoan tat man hinh chat",
                "state_id": str(done.id),
                "due_date": None,
            },
        },
    ]
    source_versions = [
        {"domain": "project", "id": str(project.id), "version": project.version},
        {"domain": "sprint", "id": str(active_sprint.id), "version": active_sprint.version},
        {"domain": "sprint", "id": str(draft_sprint.id), "version": draft_sprint.version},
        {"domain": "task", "id": str(assigned_task.id), "version": assigned_task.version},
    ]
    FakeChatPlans.register(
        plan_id=plan_id,
        project_id=project.id,
        version=1,
        digest=DIGEST,
        actions=actions,
        snapshots=snapshots,
        source_versions=source_versions,
    )

    client = plan_scope["client_for"](leader)
    reply = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="apply-all-actions-key-1",
    )
    assert reply.status_code == 200
    body = reply.json()
    assert body["data"]["plan_id"] == str(plan_id)
    assert body["data"]["applied_count"] == 9

    active_sprint.refresh_from_db()
    draft_sprint.refresh_from_db()
    assigned_task.refresh_from_db()
    sprint3 = Sprint.objects.get(project=project, name="Sprint 3")
    assert active_sprint.status == "COMPLETED"
    assert draft_sprint.status == "ACTIVE"
    assert draft_sprint.name == "Sprint 2 (Moi)"
    assert draft_sprint.start_date == date(2026, 12, 15)
    assert sprint3.status == "DRAFT"

    # Unset fields serialized as None (story_points, description_html, sprint) stay preserved;
    # due_date in snapshot.after=None was cleared cleanly!
    assert assigned_task.title == "Hoan tat man hinh chat"
    assert assigned_task.state_id == done.id
    assert assigned_task.completed_at is not None
    assert assigned_task.story_points == 5
    assert assigned_task.description_html == "<p>Mo ta goc</p>"
    assert assigned_task.due_date is None

    # Task rollover moved assigned_task's active sprint to sprint3, not unassigned it!
    assert SprintTask.objects.filter(
        sprint=sprint3, task=assigned_task, ended_at__isnull=True
    ).exists()

    # Check AI provenance & hierarchy on newly created parent and subtask
    created_parent = Task.objects.get(
        project=project, ai_proposal_id=str(plan_id), ai_local_id="parent_task"
    )
    created_sub = Task.objects.get(
        project=project, ai_proposal_id=str(plan_id), ai_local_id="subtask_1"
    )
    assert created_parent.source == "AI_BACKLOG"
    assert created_parent.ai_revision == "1"
    assert created_parent.ai_payload_hash == DIGEST
    assert created_sub.source == "AI_DECOMPOSED"
    assert created_sub.parent_id == created_parent.id
    assert Comment.objects.filter(task=created_sub).count() == 1
    assert Comment.objects.filter(project=project).count() == 1
    assert WorkActivity.objects.filter(project=project).exists()
    assert OutboxEvent.objects.filter(aggregate_id__in=[created_parent.id, sprint3.id]).exists()

    receipt_row = IdempotencyRecord.objects.get(ai_proposal_id=str(plan_id))
    assert receipt_row.status == "COMPLETED"
    assert receipt_row.expires_at is None

    fetched_receipt = client.get(_receipt_url(project.id, plan_id))
    assert fetched_receipt.status_code == 200
    assert fetched_receipt.json()["data"] == body["data"]


@pytest.mark.case_id("TC_US1_02_007")
def test_apply_chat_plan_sequential_sprint_reassignment_and_removal(plan_scope):
    project = plan_scope["project"]
    leader = plan_scope["leader"]
    active_sprint = plan_scope["active_sprint"]
    draft_sprint = plan_scope["draft_sprint"]
    task = plan_scope["other_task"]
    plan_id = uuid4()

    FakeChatPlans.register(
        plan_id=plan_id,
        project_id=project.id,
        version=1,
        digest=DIGEST,
        actions=[
            {
                "action_id": "remove_from_s1",
                "depends_on": [],
                "type": "update_task",
                "target": {"kind": "task", "task_id": str(task.id), "version": task.version},
                "fields": {"sprint": None, "scope_change_reason": "Dua khoi sprint 1"},
            },
            {
                "action_id": "move_to_s2",
                "depends_on": ["remove_from_s1"],
                "type": "update_task",
                "target": {"kind": "task", "task_id": str(task.id), "version": task.version},
                "fields": {
                    "sprint": {
                        "kind": "sprint",
                        "sprint_id": str(draft_sprint.id),
                        "version": draft_sprint.version,
                    }
                },
            },
        ],
        snapshots=[
            {
                "action_id": "remove_from_s1",
                "before": {"sprint": str(active_sprint.id)},
                "after": {"sprint": None},
            },
            {
                "action_id": "move_to_s2",
                "before": {"sprint": None},
                "after": {"sprint": str(draft_sprint.id)},
            },
        ],
    )

    client = plan_scope["client_for"](leader)
    reply = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="sequential-sprint-move-1",
    )
    assert reply.status_code == 200
    assert not SprintTask.objects.filter(
        sprint=active_sprint, task=task, ended_at__isnull=True
    ).exists()
    assert SprintTask.objects.filter(sprint=draft_sprint, task=task, ended_at__isnull=True).exists()


@pytest.mark.case_id("TC_US1_02_010")
def test_apply_chat_plan_idempotency_replay_and_duplicate_conflict(plan_scope):
    project = plan_scope["project"]
    leader = plan_scope["leader"]
    plan_id = uuid4()
    FakeChatPlans.register(
        plan_id=plan_id,
        project_id=project.id,
        version=1,
        digest=DIGEST,
        actions=[{"action_id": "c1", "type": "create_task", "fields": {"title": "Task duy nhat"}}],
    )
    client = plan_scope["client_for"](leader)

    missing_key = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
    )
    assert missing_key.status_code == 400
    assert missing_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"

    first = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-replay-key",
    )
    assert first.status_code == 200
    assert len(FakeChatPlans.calls) == 1

    # Replay with exact same key & body returns committed receipt without calling AI Service again
    replay = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-replay-key",
    )
    assert replay.status_code == 200
    assert replay.json()["data"] == first.json()["data"]
    assert len(FakeChatPlans.calls) == 1

    # Same key with different body conflicts
    reused = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": ALT_DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-replay-key",
    )
    assert reused.status_code == 422
    assert reused.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_PAYLOAD"

    # Different key for already-applied plan_id conflicts cleanly without duplicating task
    duplicate = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="idem-other-key",
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "AI_OPERATION_CONFLICT"
    assert Task.objects.filter(project=project, ai_proposal_id=str(plan_id)).count() == 1


@pytest.mark.case_id("TC_US1_02_011")
def test_apply_chat_plan_rolls_back_atomically_on_mid_plan_failure(plan_scope):
    project = plan_scope["project"]
    leader = plan_scope["leader"]
    assigned_task = plan_scope["assigned_task"]
    plan_id = uuid4()
    FakeChatPlans.register(
        plan_id=plan_id,
        project_id=project.id,
        version=1,
        digest=DIGEST,
        actions=[
            {"action_id": "s1", "type": "create_sprint", "fields": {"name": "Sprint rollback"}},
            {"action_id": "t1", "type": "create_task", "fields": {"title": "Task rollback"}},
            {
                "action_id": "bad_update",
                "depends_on": ["t1"],
                "type": "update_task",
                "target": {
                    "kind": "task",
                    "task_id": str(assigned_task.id),
                    "version": assigned_task.version,
                },
                "fields": {"state_id": str(uuid4())},
            },
        ],
    )
    before_tasks = Task.objects.filter(project=project).count()
    before_sprints = Sprint.objects.filter(project=project).count()

    client = plan_scope["client_for"](leader)
    reply = client.post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="rollback-key",
    )
    assert reply.status_code == 422
    assert Task.objects.filter(project=project).count() == before_tasks
    assert Sprint.objects.filter(project=project).count() == before_sprints
    assert not IdempotencyRecord.objects.filter(ai_proposal_id=str(plan_id)).exists()


@pytest.mark.case_id("TC_US1_02_012")
def test_apply_chat_plan_rejects_version_conflict_without_mutating(plan_scope):
    project = plan_scope["project"]
    leader = plan_scope["leader"]
    assigned_task = plan_scope["assigned_task"]
    plan_id = uuid4()
    FakeChatPlans.register(
        plan_id=plan_id,
        project_id=project.id,
        version=1,
        digest=DIGEST,
        actions=[
            {
                "action_id": "u1",
                "type": "update_task",
                "target": {
                    "kind": "task",
                    "task_id": str(assigned_task.id),
                    "version": assigned_task.version,
                },
                "fields": {"title": "Ban cap nhat cu"},
            }
        ],
    )
    assigned_task.version += 1
    assigned_task.save(update_fields=["version"])

    reply = plan_scope["client_for"](leader).post(
        _apply_url(project.id),
        {"plan_id": str(plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="conflict-key",
    )
    assert reply.status_code == 409
    assert reply.json()["error"]["code"] == "VERSION_CONFLICT"
    assigned_task.refresh_from_db()
    assert assigned_task.title == "Xay dung man hinh chat"


@pytest.mark.case_id("TC_US1_02_008")
def test_apply_chat_plan_enforces_member_teacher_and_outsider_permissions(plan_scope):
    project = plan_scope["project"]
    member = plan_scope["member"]
    teacher = plan_scope["teacher"]
    outsider = plan_scope["outsider"]
    assigned_task = plan_scope["assigned_task"]
    other_task = plan_scope["other_task"]
    doing = plan_scope["states"]["doing"]

    # Member CAN update assigned task narrow fields & add comments
    allowed_plan_id = uuid4()
    FakeChatPlans.register(
        plan_id=allowed_plan_id,
        project_id=project.id,
        version=1,
        digest=DIGEST,
        actions=[
            {
                "action_id": "edit_mine",
                "type": "update_task",
                "target": {
                    "kind": "task",
                    "task_id": str(assigned_task.id),
                    "version": assigned_task.version,
                },
                "fields": {
                    "title": "Thanh vien cap nhat",
                    "state_id": str(doing.id),
                    "priority": None,
                    "due_date": None,
                },
            },
            {
                "action_id": "note",
                "depends_on": ["edit_mine"],
                "type": "add_comment",
                "target": {
                    "kind": "task",
                    "task_id": str(assigned_task.id),
                    "version": assigned_task.version,
                },
                "content_html": "<p>Dang bat dau xu ly</p>",
            },
        ],
        snapshots=[
            {
                "action_id": "edit_mine",
                "before": {"title": assigned_task.title, "state_id": str(assigned_task.state_id)},
                "after": {"title": "Thanh vien cap nhat", "state_id": str(doing.id)},
            }
        ],
    )
    member_reply = plan_scope["client_for"](member).post(
        _apply_url(project.id),
        {"plan_id": str(allowed_plan_id), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="member-allowed-plan",
    )
    assert member_reply.status_code == 200
    assigned_task.refresh_from_db()
    assert assigned_task.title == "Thanh vien cap nhat"
    assert assigned_task.state_id == doing.id

    # Member CANNOT edit unassigned task or priority
    for idx, forbidden_action in enumerate(
        [
            {
                "action_id": "unassigned",
                "type": "update_task",
                "target": {
                    "kind": "task",
                    "task_id": str(other_task.id),
                    "version": other_task.version,
                },
                "fields": {"title": "Sua viec nguoi khac"},
            },
            {
                "action_id": "bad_field",
                "type": "update_task",
                "target": {
                    "kind": "task",
                    "task_id": str(assigned_task.id),
                    "version": assigned_task.version,
                },
                "fields": {"priority": "URGENT"},
            },
            {
                "action_id": "create_restricted",
                "type": "create_task",
                "fields": {"title": "Khong duoc tao"},
            },
        ]
    ):
        pid = uuid4()
        FakeChatPlans.register(
            plan_id=pid,
            project_id=project.id,
            version=1,
            digest=DIGEST,
            actions=[forbidden_action],
        )
        denied = plan_scope["client_for"](member).post(
            _apply_url(project.id),
            {"plan_id": str(pid), "version": 1, "digest": DIGEST},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"member-denied-{idx}",
        )
        assert denied.status_code == 403

    # Outsider -> 404, Teacher -> 403
    outsider_pid = uuid4()
    assert (
        plan_scope["client_for"](outsider)
        .post(
            _apply_url(project.id),
            {"plan_id": str(outsider_pid), "version": 1, "digest": DIGEST},
            format="json",
            HTTP_IDEMPOTENCY_KEY="outsider-key",
        )
        .status_code
        == 404
    )
    teacher_reply = plan_scope["client_for"](teacher).post(
        _apply_url(project.id),
        {"plan_id": str(outsider_pid), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY="teacher-key",
    )
    assert teacher_reply.status_code == 403
    assert teacher_reply.json()["error"]["code"] == "TEACHER_MUTATION_RESTRICTED"


@pytest.mark.case_id("TC_US1_02_013")
def test_apply_chat_plan_validation_guards_update_fields_and_missing_receipt(plan_scope):
    """US1-02: Cover create/update guards, assignee updates, expired plans, and 404 receipt."""
    project = plan_scope["project"]
    leader = plan_scope["leader"]
    member = plan_scope["member"]
    todo = plan_scope["states"]["todo"]
    done = plan_scope["states"]["done"]
    assigned_task = plan_scope["assigned_task"]
    leader_client = plan_scope["client_for"](leader)

    # Receipt before apply -> 404 PLAN_RECEIPT_NOT_FOUND
    missing_receipt = leader_client.get(_receipt_url(project.id, uuid4()))
    assert missing_receipt.status_code == 404
    assert missing_receipt.json()["error"]["code"] == "PLAN_RECEIPT_NOT_FOUND"

    # Expired plan (created_at < expires_at <= now) -> 409 PLAN_EXPIRED
    expired_pid = uuid4()
    FakeChatPlans.register(
        plan_id=expired_pid,
        project_id=project.id,
        digest=DIGEST,
        actions=[{"action_id": "a1", "type": "create_task", "fields": {"title": "Expired"}}],
    )
    now = timezone.now()
    FakeChatPlans.plans[expired_pid]["created_at"] = (now - timedelta(minutes=40)).isoformat()
    FakeChatPlans.plans[expired_pid]["expires_at"] = (now - timedelta(minutes=5)).isoformat()
    expired_resp = leader_client.post(
        _apply_url(project.id),
        {"plan_id": str(expired_pid), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"exp-{uuid4().hex}",
    )
    assert expired_resp.status_code == 409
    assert expired_resp.json()["error"]["code"] == "PLAN_EXPIRED"

    # Domain validation & hierarchy guards inside ai_plans service -> 422 VALIDATION_ERROR
    existing_subtask = Task.objects.create(
        project=project,
        sequence_id=99,
        state=todo,
        type="SUBTASK",
        parent=assigned_task,
        title="Subtask co san",
        created_by_user_id=leader.id,
    )
    invalid_actions = [
        {"action_id": "c1", "type": "create_task", "fields": {"title": "   "}},
        {"action_id": "c2", "type": "create_task", "fields": {"title": "Bad type", "type": "EPIC"}},
        {
            "action_id": "c3",
            "type": "create_task",
            "fields": {"title": "Bad priority", "priority": "CRITICAL"},
        },
        {
            "action_id": "c4",
            "type": "create_task",
            "fields": {"title": "Orphan subtask", "type": "SUBTASK"},
        },
        {
            "action_id": "c5",
            "type": "create_task",
            "fields": {
                "title": "Task with parent",
                "type": "TASK",
                "parent": {"task_id": str(assigned_task.id), "version": assigned_task.version},
            },
        },
        {
            "action_id": "c6",
            "type": "create_task",
            "fields": {
                "title": "Nested subtask",
                "type": "SUBTASK",
                "parent": {
                    "task_id": str(existing_subtask.id),
                    "version": existing_subtask.version,
                },
            },
        },
    ]
    before_count = Task.objects.filter(project=project).count()
    for action in invalid_actions:
        pid = uuid4()
        FakeChatPlans.register(
            plan_id=pid,
            project_id=project.id,
            digest=DIGEST,
            actions=[action],
        )
        resp = leader_client.post(
            _apply_url(project.id),
            {"plan_id": str(pid), "version": 1, "digest": DIGEST},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"inv-{uuid4().hex}",
        )
        assert resp.status_code == 422, (action["action_id"], resp.content)
        assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
    assert Task.objects.filter(project=project).count() == before_count

    # Complete task first, then update fields (description, AC, priority, points, reopen, assignees)
    assigned_task.state = done
    assigned_task.completed_at = timezone.now()
    assigned_task.save(update_fields=["state", "completed_at"])
    assigned_task.refresh_from_db()

    upd_pid = uuid4()
    FakeChatPlans.register(
        plan_id=upd_pid,
        project_id=project.id,
        digest=DIGEST,
        actions=[
            {
                "action_id": "u1",
                "type": "update_task",
                "target": {"task_id": str(assigned_task.id), "version": assigned_task.version},
                "fields": {
                    "title": "Man hinh chat da cap nhat",
                    "description_html": "<p>Mo ta moi</p>",
                    "acceptance_criteria": "<p>AC moi</p>",
                    "priority": "HIGH",
                    "story_points": 5,
                    "state_id": str(todo.id),
                    "assignee_ids": [str(leader.id), str(member.id)],
                },
            }
        ],
    )
    upd_resp = leader_client.post(
        _apply_url(project.id),
        {"plan_id": str(upd_pid), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"upd-{uuid4().hex}",
    )
    assert upd_resp.status_code == 200, upd_resp.content
    assigned_task.refresh_from_db()
    assert assigned_task.title == "Man hinh chat da cap nhat"
    assert assigned_task.priority == "HIGH"
    assert assigned_task.story_points == 5
    assert assigned_task.state_id == todo.id
    assert assigned_task.completed_at is None
    assert set(assigned_task.assignments.values_list("user_id", flat=True)) == {
        leader.id,
        member.id,
    }

    # Verify duplicate plan_id with a fresh Idempotency-Key returns 409 AI_OPERATION_CONFLICT
    dup_resp = leader_client.post(
        _apply_url(project.id),
        {"plan_id": str(upd_pid), "version": 1, "digest": DIGEST},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"upd-dup-{uuid4().hex}",
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "AI_OPERATION_CONFLICT"
