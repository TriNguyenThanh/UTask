"""Integration tests for US-01..US-04 Work workflows on real PostgreSQL."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pytest
from django.db import transaction
from rest_framework.test import APIClient

from apps.accounts.models import User, UserSession
from apps.activities.models import WorkActivity
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, StudyGroup
from apps.integrations.models import TaskGitHubLink
from apps.integrations.services.links import ingest_reference
from apps.messaging.models import OutboxEvent
from apps.projects.models import Project, ProjectMember, State
from apps.tasks.models import Task, TaskRelation
from apps.tasks.services.workflow import bulk_transition
from common.errors import CoreAPIError
from infrastructure.ai import VerifiedProposal
from infrastructure.integration import ReferenceFact

pytestmark = pytest.mark.integration


def _idem(key: str | None = None) -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": key or str(uuid4())}


def _session_client(user: User) -> APIClient:
    refresh = FamilyRefreshToken.for_user(user)
    session_id = uuid4()
    family = uuid4()
    refresh["session_id"] = str(session_id)
    refresh["token_family"] = str(family)
    refresh["family_exp"] = refresh["exp"]
    raw_refresh = str(refresh)
    UserSession.objects.create(
        id=session_id,
        user=user,
        token_family=family,
        refresh_token_hash=hashlib.sha256(raw_refresh.encode()).hexdigest(),
        refresh_jti=refresh["jti"],
        ip_address="127.0.0.1",
        user_agent="pytest-work-btl",
        expires_at=token_expiry(refresh),
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    client.user = user
    return client


@dataclass
class WorkBtlBundle:
    teacher: User
    leader: User
    member1: User
    member2: User
    left_member: User
    outsider: User
    leader_client: APIClient
    member1_client: APIClient
    member2_client: APIClient
    outsider_client: APIClient
    project: Project
    project_id: str

    def create_task(self, title: str = "Task mặc định", **extra: Any) -> dict[str, Any]:
        resp = self.leader_client.post(
            f"/api/work/projects/{self.project_id}/tasks/",
            {"title": title, **extra},
            format="json",
            **_idem(),
        )
        assert resp.status_code == 201, resp.content
        return resp.json()["data"]


@pytest.fixture
def work_btl(db, make_user) -> WorkBtlBundle:
    del db
    teacher = make_user(roles=("TEACHER",), first_name="Lan", last_name="Pham")
    leader = make_user(
        roles=("STUDENT",),
        first_name="An",
        last_name="Nguyen",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    member1 = make_user(
        roles=("STUDENT",),
        first_name="Binh",
        last_name="Tran",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    member2 = make_user(
        roles=("STUDENT",),
        first_name="Chi",
        last_name="Hoang",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    left_member = make_user(
        roles=("STUDENT",),
        first_name="Dung",
        last_name="Vo",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    outsider = make_user(
        roles=("STUDENT",),
        first_name="Em",
        last_name="Le",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )

    course = Course.objects.create(
        created_by_id=teacher.pk,
        code=f"SW{uuid4().hex[:6].upper()}",
        name="Kiểm thử phần mềm",
    )
    today = datetime.now(UTC).date()
    section = ClassSection.objects.create(
        course=course,
        code=f"CLS{uuid4().hex[:6].upper()}",
        name="Lớp KTPM-01",
        term="2026-1",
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
        class_section=section, name="Nhóm BTL", status="ACTIVE", source_version=1
    )
    for usr, role in [(leader, "LEADER"), (member1, "MEMBER"), (member2, "MEMBER")]:
        enr = Enrollment.objects.create(
            class_section=section, user_id=usr.pk, status="ACTIVE", source="TEACHER"
        )
        GroupMember.objects.create(
            class_section=section, group=group, enrollment=enr, role=role, status="ACTIVE"
        )

    leader_client = _session_client(leader)
    identifier = f"B{uuid4().hex[:5].upper()}"
    proj_resp = leader_client.post(
        "/api/work/projects/",
        {
            "identifier": identifier,
            "name": "Dự án BTL Kiểm thử",
            "description": "Quản lý kiểm thử",
            "target_goals": "Đạt coverage > 90%",
            "tech_stack": {"backend": "Django", "frontend": "React"},
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=60)).isoformat(),
            "classroom_group_id": str(group.pk),
        },
        format="json",
        **_idem(),
    )
    assert proj_resp.status_code == 201, proj_resp.content
    project_id = proj_resp.json()["data"]["id"]
    project = Project.objects.get(pk=project_id)

    # Seed an inactive (LEFT) ProjectMember to cover TC_US04_006
    ProjectMember.objects.create(
        project=project,
        user_id=left_member.pk,
        role="MEMBER",
        status="LEFT",
        joined_at=datetime.now(UTC) - timedelta(days=5),
        left_at=datetime.now(UTC),
    )

    return WorkBtlBundle(
        teacher=teacher,
        leader=leader,
        member1=member1,
        member2=member2,
        left_member=left_member,
        outsider=outsider,
        leader_client=leader_client,
        member1_client=_session_client(member1),
        member2_client=_session_client(member2),
        outsider_client=_session_client(outsider),
        project=project,
        project_id=project_id,
    )


@pytest.mark.case_id(
    "TC_US04_001",
    "TC_US04_002",
    "TC_US04_003",
    "TC_US04_004",
    "TC_US04_005",
    "TC_US04_006",
    "TC_US04_011",
    "TC_US04_012",
    "TC_US04_013",
)
def test_us04_task_creation_listing_assignment_idempotency_and_audit(work_btl: WorkBtlBundle):
    # Missing Idempotency-Key -> 400 (TC_US04_011)
    missing_key = work_btl.leader_client.post(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        {"title": "Thiếu key"},
        format="json",
    )
    assert missing_key.status_code == 400

    # Regular member cannot create project tasks -> 403 (TC_US04_003)
    member_try = work_btl.member1_client.post(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        {"title": "Member thử tạo"},
        format="json",
        **_idem(),
    )
    assert member_try.status_code == 403
    assert member_try.json()["error"]["code"] == "LEADER_PERMISSION_REQUIRED"

    # Outsider -> 404 (TC_US04_004)
    outsider_try = work_btl.outsider_client.post(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        {"title": "Outsider thử tạo"},
        format="json",
        **_idem(),
    )
    assert outsider_try.status_code == 404

    # Outsider or LEFT assignee rejected with 422 MEMBER_NOT_ACTIVE (TC_US04_005, TC_US04_006)
    for bad_user in (work_btl.outsider, work_btl.left_member):
        bad_assign = work_btl.leader_client.post(
            f"/api/work/projects/{work_btl.project_id}/tasks/",
            {"title": "Giao sai người", "assignee_ids": [str(bad_user.pk)]},
            format="json",
            **_idem(),
        )
        assert bad_assign.status_code == 422
        assert bad_assign.json()["error"]["code"] == "MEMBER_NOT_ACTIVE"

    # Leader creates task 1 with full fields & active assignee + idempotency replay
    key_1 = _idem()
    payload_1 = {
        "title": "Xây dựng API đăng nhập",
        "description_html": "<p>Hỗ trợ JWT RS256</p>",
        "type": "TASK",
        "priority": "HIGH",
        "story_points": 5,
        "due_date": (datetime.now(UTC).date() + timedelta(days=7)).isoformat(),
        "assignee_ids": [str(work_btl.member1.pk)],
    }
    resp_1 = work_btl.leader_client.post(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        payload_1,
        format="json",
        **key_1,
    )
    assert resp_1.status_code == 201, resp_1.content
    task_1 = resp_1.json()["data"]
    assert task_1["sequence_id"] == 1
    assert task_1["code"] == f"{work_btl.project.identifier}-1"
    assert task_1["assignee_ids"] == [str(work_btl.member1.pk)]

    replay_1 = work_btl.leader_client.post(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        payload_1,
        format="json",
        **key_1,
    )
    assert replay_1.status_code == 201
    assert replay_1.json()["data"]["id"] == task_1["id"]
    assert Task.objects.filter(project_id=work_btl.project_id).count() == 1

    # Second task receives unique sequential code (TC_US04_002)
    task_2 = work_btl.create_task("Viết test tích hợp")
    assert task_2["sequence_id"] == 2
    assert task_2["code"] == f"{work_btl.project.identifier}-2"

    # Exercise GET /api/work/projects/{id}/tasks/ listing & query validation
    list_ok = work_btl.member1_client.get(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        {"is_blocked": "false", "page_size": "10"},
    )
    assert list_ok.status_code == 200
    assert len(list_ok.json()["data"]) == 2

    bad_param = work_btl.member1_client.get(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        {"bogus_param": "1"},
    )
    assert bad_param.status_code == 400
    assert bad_param.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_filter = work_btl.member1_client.get(
        f"/api/work/projects/{work_btl.project_id}/tasks/",
        {"priority": "NOT_A_PRIORITY"},
    )
    assert bad_filter.status_code == 400
    assert bad_filter.json()["error"]["code"] == "VALIDATION_ERROR"

    # Update assignment to member2 and check WorkActivity + OutboxEvent (TC_US04_013)
    patch_resp = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_1['id']}/",
        {"expected_version": task_1["version"], "assignee_ids": [str(work_btl.member2.pk)]},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["data"]["assignee_ids"] == [str(work_btl.member2.pk)]
    assert WorkActivity.objects.filter(task_id=task_1["id"], verb="created").exists()
    assert OutboxEvent.objects.filter(
        aggregate_id=task_1["id"], event_type="task.assigned"
    ).exists()


@pytest.mark.case_id(
    "TC_US03_001",
    "TC_US03_002",
    "TC_US03_003",
    "TC_US03_004",
    "TC_US03_005",
    "TC_US03_008",
    "TC_US03_009",
    "TC_US03_010",
    "TC_US03_011",
)
def test_us03_task_blocking_unblocking_and_workflow_ordering_guards(work_btl: WorkBtlBundle):
    task_a = work_btl.create_task("Task A", assignee_ids=[str(work_btl.member1.pk)])
    task_b = work_btl.create_task("Task B")
    task_c = work_btl.create_task("Task C")

    # Empty or whitespace-only blocked_reason rejected -> 400 (TC_US03_005)
    for bad_reason in ("", "   \t\n  "):
        bad_block = work_btl.member1_client.patch(
            f"/api/work/tasks/{task_a['id']}/block/",
            {"expected_version": task_a["version"], "blocked_reason": bad_reason},
            format="json",
        )
        assert bad_block.status_code == 400

    # Unassigned member2 cannot block task_a -> 403 (TC_US03_003)
    unassigned_try = work_btl.member2_client.patch(
        f"/api/work/tasks/{task_a['id']}/block/",
        {"expected_version": task_a["version"], "blocked_reason": "Không có quyền"},
        format="json",
    )
    assert unassigned_try.status_code == 403
    assert unassigned_try.json()["error"]["code"] == "PERMISSION_DENIED"

    # Outsider -> 404 (TC_US03_004)
    outsider_try = work_btl.outsider_client.patch(
        f"/api/work/tasks/{task_a['id']}/block/",
        {"expected_version": task_a["version"], "blocked_reason": "Ngoài dự án"},
        format="json",
    )
    assert outsider_try.status_code == 404

    # Stale version -> 409 VERSION_CONFLICT (TC_US03_009)
    stale_try = work_btl.member1_client.patch(
        f"/api/work/tasks/{task_a['id']}/block/",
        {"expected_version": 999, "blocked_reason": "Version cũ"},
        format="json",
    )
    assert stale_try.status_code == 409
    assert stale_try.json()["error"]["code"] == "VERSION_CONFLICT"

    # Assigned member1 blocks task_a successfully (TC_US03_001)
    blocked_resp = work_btl.member1_client.patch(
        f"/api/work/tasks/{task_a['id']}/block/",
        {"expected_version": task_a["version"], "blocked_reason": "Đang chờ tài liệu API"},
        format="json",
    )
    assert blocked_resp.status_code == 200
    blocked_data = blocked_resp.json()["data"]
    assert blocked_data["is_blocked"] is True
    assert blocked_data["blocked_reason"] == "Đang chờ tài liệu API"

    # Leader and member2 can read blocked_reason (TC_US03_006)
    detail_resp = work_btl.member2_client.get(f"/api/work/tasks/{task_a['id']}/")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["data"]["blocked_reason"] == "Đang chờ tài liệu API"

    # Leader unblocks task_a (TC_US03_002, TC_US03_010, TC_US03_011)
    unblock_resp = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_a['id']}/unblock/",
        {"expected_version": blocked_data["version"]},
        format="json",
    )
    assert unblock_resp.status_code == 200
    unblocked_data = unblock_resp.json()["data"]
    assert unblocked_data["is_blocked"] is False
    assert unblocked_data["blocked_reason"] is None
    assert WorkActivity.objects.filter(task_id=task_a["id"], field="is_blocked").count() == 2
    assert OutboxEvent.objects.filter(aggregate_id=task_a["id"], event_type="task.blocked").exists()
    assert OutboxEvent.objects.filter(
        aggregate_id=task_a["id"], event_type="task.unblocked"
    ).exists()

    # Transition workflow checks + rank_for_position edge branches
    completed_state = State.objects.filter(project=work_btl.project, group="COMPLETED").first()
    started_state = State.objects.filter(project=work_btl.project, group="STARTED").first()
    assert completed_state is not None
    assert started_state is not None

    # Nonexistent target state -> 422
    bad_state = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_a['id']}/transition/",
        {"expected_version": unblocked_data["version"], "target_state_id": str(uuid4())},
        format="json",
    )
    assert bad_state.status_code == 422

    # Move task_a to empty completed_state -> 200 (sort_order = 10000.0)
    move_a = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_a['id']}/transition/",
        {
            "expected_version": unblocked_data["version"],
            "target_state_id": str(completed_state.pk),
        },
        format="json",
    )
    assert move_a.status_code == 200
    moved_a = move_a.json()["data"]

    # Blocking a COMPLETED task is rejected -> 400 INVALID_OPERATION (TC_US03_008)
    block_done = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_a['id']}/block/",
        {"expected_version": moved_a["version"], "blocked_reason": "Đã xong"},
        format="json",
    )
    assert block_done.status_code == 400
    assert block_done.json()["error"]["code"] == "INVALID_OPERATION"

    # Transition ordering guards: missing neighbors on non-empty column, self-neighbor, wrong col
    move_b_started = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_b['id']}/transition/",
        {"expected_version": task_b["version"], "target_state_id": str(started_state.pk)},
        format="json",
    )
    assert move_b_started.status_code == 200
    task_b = move_b_started.json()["data"]

    no_neighbor = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_c['id']}/transition/",
        {"expected_version": task_c["version"], "target_state_id": str(started_state.pk)},
        format="json",
    )
    assert no_neighbor.status_code == 409

    self_neighbor = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_b['id']}/transition/",
        {
            "expected_version": task_b["version"],
            "target_state_id": str(started_state.pk),
            "previous_task_id": task_b["id"],
        },
        format="json",
    )
    assert self_neighbor.status_code == 409

    wrong_col_neighbor = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_c['id']}/transition/",
        {
            "expected_version": task_c["version"],
            "target_state_id": str(started_state.pk),
            "previous_task_id": task_a["id"],
        },
        format="json",
    )
    assert wrong_col_neighbor.status_code == 409

    # Put task_c after task_b, then create task_d and force equal sort_order to trigger rebalance
    move_c_started = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_c['id']}/transition/",
        {
            "expected_version": task_c["version"],
            "target_state_id": str(started_state.pk),
            "previous_task_id": task_b["id"],
        },
        format="json",
    )
    assert move_c_started.status_code == 200

    task_d = work_btl.create_task("Task D")
    # Non-adjacent neighbor guard (previous=task_b, next=task_d is missing task_c in between)
    Task.objects.filter(pk__in=[task_b["id"], task_c["id"]]).update(sort_order=10000.0)
    non_adj = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_d['id']}/transition/",
        {
            "expected_version": task_d["version"],
            "target_state_id": str(started_state.pk),
            "previous_task_id": task_b["id"],
            "next_task_id": task_d["id"],
        },
        format="json",
    )
    assert non_adj.status_code == 409

    # Insert task_d between colliding neighbors in deterministic (sort_order, id) order
    first_neighbor_id, second_neighbor_id = sorted([task_b["id"], task_c["id"]], key=UUID)
    rebalanced = work_btl.leader_client.patch(
        f"/api/work/tasks/{task_d['id']}/transition/",
        {
            "expected_version": task_d["version"],
            "target_state_id": str(started_state.pk),
            "previous_task_id": first_neighbor_id,
            "next_task_id": second_neighbor_id,
        },
        format="json",
    )
    assert rebalanced.status_code == 200
    assert OutboxEvent.objects.filter(event_type="task.reordered").exists()

    # Exercise bulk_transition guards (foreign state, foreign task, no-op already in target state)
    foreign_state = State(project=Project(identifier="OTH"), name="Foreign", group="STARTED")
    with transaction.atomic():
        with pytest.raises(CoreAPIError) as f_state_exc:
            bulk_transition(
                project=work_btl.project,
                actor=work_btl.leader,
                task_ids=[UUID(task_b["id"])],
                target_state=foreign_state,
            )
        assert f_state_exc.value.code == "INVALID_OPERATION"

        with pytest.raises(CoreAPIError) as f_task_exc:
            bulk_transition(
                project=work_btl.project,
                actor=work_btl.leader,
                task_ids=[uuid4()],
                target_state=started_state,
            )
        assert f_task_exc.value.code == "INVALID_OPERATION"

        noop_res = bulk_transition(
            project=work_btl.project,
            actor=work_btl.leader,
            task_ids=[UUID(task_b["id"])],
            target_state=started_state,
        )
        assert len(noop_res) == 1

        empty_res = bulk_transition(
            project=work_btl.project,
            actor=work_btl.leader,
            task_ids=[],
            target_state=started_state,
        )
        assert empty_res == []


@pytest.mark.case_id(
    "TC_US01_001",
    "TC_US01_005",
    "TC_US01_007",
    "TC_US01_008",
    "TC_US01_010",
    "TC_US01_011",
    "TC_US01_013",
    "TC_US01_014",
)
def test_us01_github_task_links_lifecycle_dedup_and_pr_merged_rule(work_btl: WorkBtlBundle):
    task = work_btl.create_task("Liên kết PR GitHub")

    # Project not connected yet -> 400 INVALID_OPERATION (TC_US01_005)
    no_conn = work_btl.member1_client.post(
        f"/api/work/tasks/{task['id']}/github-links/",
        {"link_type": "PULL_REQUEST", "github_ref_id": "42"},
        format="json",
        **_idem(),
    )
    assert no_conn.status_code == 400
    assert no_conn.json()["error"]["code"] == "INVALID_OPERATION"

    # Connect main repository on Project
    Project.objects.filter(pk=work_btl.project_id).update(
        github_connection_status="CONNECTED",
        github_repo_id="repo-main",
        github_repo_owner="utask-org",
        github_repo_name="utask-app",
        github_default_branch="main",
        github_connection_generation=1,
    )

    fake_fact = ReferenceFact(
        project_id=UUID(work_btl.project_id),
        repo_id="repo-main",
        generation=1,
        source_version=1,
        link_type="PULL_REQUEST",
        ref_id="42",
        title="feat: add auth login",
        status="OPEN",
        url="https://github.com/utask-org/utask-app/pull/42",
        is_verified=True,
        synced_at=datetime.now(UTC),
    )
    fake_client = MagicMock()
    fake_client.verify_reference.return_value = fake_fact

    link_key = _idem()
    with patch("apps.integrations.services.links.integration_client", return_value=fake_client):
        created = work_btl.member1_client.post(
            f"/api/work/tasks/{task['id']}/github-links/",
            {"link_type": "PULL_REQUEST", "github_ref_id": "#42"},
            format="json",
            **link_key,
        )
        assert created.status_code == 201, created.content
        link_data = created.json()["data"]
        assert link_data["github_ref_id"] == "42"
        assert link_data["confirmation_status"] == "CONFIRMED"

        # Replay with same key -> no duplicate TaskGitHubLink (TC_US01_008)
        replayed = work_btl.member1_client.post(
            f"/api/work/tasks/{task['id']}/github-links/",
            {"link_type": "PULL_REQUEST", "github_ref_id": "#42"},
            format="json",
            **link_key,
        )
        assert replayed.status_code == 201
        assert (
            TaskGitHubLink.objects.filter(task_id=task["id"], deleted_at__isnull=True).count() == 1
        )

    # GET github-links and GET expanded task detail return link summary (TC_US01_004)
    list_links = work_btl.member1_client.get(f"/api/work/tasks/{task['id']}/github-links/")
    assert list_links.status_code == 200
    assert len(list_links.json()["data"]) == 1

    task_detail = work_btl.member1_client.get(
        f"/api/work/tasks/{task['id']}/", {"expand": "github_links"}
    )
    assert task_detail.status_code == 200
    assert task_detail.json()["data"]["github_links"][0]["github_ref_id"] == "42"

    # Outsider cannot view, create, or delete links -> 404 (TC_US01_010)
    assert (
        work_btl.outsider_client.get(f"/api/work/tasks/{task['id']}/github-links/").status_code
        == 404
    )
    assert (
        work_btl.outsider_client.post(
            f"/api/work/tasks/{task['id']}/github-links/",
            {"link_type": "BRANCH", "github_ref_id": "main"},
            format="json",
            **_idem(),
        ).status_code
        == 404
    )

    # Merged PR snapshot updates link status without auto-completing task (TC_US01_013)
    merged_fact = ReferenceFact(
        project_id=UUID(work_btl.project_id),
        repo_id="repo-main",
        generation=1,
        source_version=2,
        link_type="PULL_REQUEST",
        ref_id="42",
        title="feat: add auth login",
        status="MERGED",
        url="https://github.com/utask-org/utask-app/pull/42",
        is_verified=True,
        synced_at=datetime.now(UTC) + timedelta(minutes=1),
    )
    updated_link, changed = ingest_reference(UUID(task["id"]), merged_fact, verified_snapshot=True)
    assert changed is True
    assert updated_link.github_status == "MERGED"
    task_row = Task.objects.select_related("state").get(pk=task["id"])
    assert task_row.state.group != "COMPLETED"
    assert task_row.completed_at is None

    # Unlink soft-deletes in UTask only and records activity (TC_US01_011, TC_US01_014)
    unlinked = work_btl.member1_client.delete(
        f"/api/work/tasks/{task['id']}/github-links/{link_data['id']}/"
    )
    assert unlinked.status_code == 200
    assert TaskGitHubLink.objects.filter(pk=link_data["id"], deleted_at__isnull=False).exists()
    assert WorkActivity.objects.filter(task_id=task["id"], field="github_links").count() >= 3


@pytest.mark.case_id(
    "TC_US02_005",
    "TC_US02_006",
    "TC_US02_008",
    "TC_US02_009",
    "TC_US02_010",
    "TC_US02_011",
)
def test_us02_ai_backlog_bulk_apply_permissions_provenance_and_idempotency(
    work_btl: WorkBtlBundle,
):
    payload = {
        "proposal_id": "prop-btl-01",
        "context_version": 1,
        "expected_project_version": work_btl.project.version,
        "tasks": [
            {
                "local_id": "t1",
                "ai_revision": "r1",
                "title": "Thiết kế DB",
                "description_html": "<p>Tạo schema</p>",
                "acceptance_criteria": "Đạt 3NF",
                "priority": "HIGH",
                "story_points": 3,
                "dependencies": [],
            },
            {
                "local_id": "t2",
                "ai_revision": "r1",
                "title": "Viết API",
                "description_html": "<p>CRUD</p>",
                "acceptance_criteria": "Trả envelope chuẩn",
                "priority": "MEDIUM",
                "story_points": 5,
                "dependencies": ["t1"],
            },
        ],
    }

    # Regular member cannot approve backlog AI proposal -> 403 (TC_US02_008)
    member_try = work_btl.member1_client.post(
        f"/api/work/projects/{work_btl.project_id}/tasks/bulk-apply-ai/",
        payload,
        format="json",
        **_idem(),
    )
    assert member_try.status_code == 403
    assert member_try.json()["error"]["code"] == "LEADER_PERMISSION_REQUIRED"

    proof = VerifiedProposal(
        project_id=UUID(work_btl.project_id),
        proposal_id="prop-btl-01",
        kind="BACKLOG",
        context_version=1,
        item_revisions={"t1": "r1", "t2": "r1"},
        actor_ids=frozenset({work_btl.leader.pk}),
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )

    apply_key = _idem()
    with patch("apps.tasks.views.ai.verified_proof", return_value=proof):
        applied = work_btl.leader_client.post(
            f"/api/work/projects/{work_btl.project_id}/tasks/bulk-apply-ai/",
            payload,
            format="json",
            **apply_key,
        )
        assert applied.status_code == 201, applied.content
        result = applied.json()["data"]
        assert result["created_count"] == 2
        assert result["source"] == "AI_BACKLOG"
        assert (
            Task.objects.filter(
                project_id=work_btl.project_id, source="AI_BACKLOG", ai_proposal_id="prop-btl-01"
            ).count()
            == 2
        )
        assert TaskRelation.objects.filter(relation_type="BLOCKS").count() == 1
        assert OutboxEvent.objects.filter(event_type="work.ai_proposal.applied").exists()

        # Idempotency replay with same key & payload -> no duplicates (TC_US02_010)
        replayed = work_btl.leader_client.post(
            f"/api/work/projects/{work_btl.project_id}/tasks/bulk-apply-ai/",
            payload,
            format="json",
            **apply_key,
        )
        assert replayed.status_code == 201
        assert Task.objects.filter(project_id=work_btl.project_id).count() == 2

        # Conflicting modification under new key -> 422 AI_ITEM_PAYLOAD_CONFLICT (TC_US02_011)
        conflict_payload = {
            **payload,
            "tasks": [{**payload["tasks"][0], "title": "Tiêu đề đã bị sửa"}],
        }
        conflict = work_btl.leader_client.post(
            f"/api/work/projects/{work_btl.project_id}/tasks/bulk-apply-ai/",
            conflict_payload,
            format="json",
            **_idem(),
        )
        assert conflict.status_code == 422
        assert conflict.json()["error"]["code"] == "AI_ITEM_PAYLOAD_CONFLICT"
