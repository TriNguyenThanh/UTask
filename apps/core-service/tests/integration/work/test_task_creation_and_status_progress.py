"""Integration tests for US1-03 (task creation) and US2-04 (status workflow & project progress)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User, UserSession
from apps.activities.models import WorkActivity
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, StudyGroup
from apps.messaging.models import OutboxEvent
from apps.projects.models import Project, ProjectMember, State
from apps.tasks.models import Task
from apps.tasks.queries.my_work import business_today

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _idem(key: str | None = None) -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": key or str(uuid4())}


def _session_client(user: User) -> APIClient:
    refresh = FamilyRefreshToken.for_user(user)
    session_id, family = uuid4(), uuid4()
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
        user_agent="pytest-work-us2",
        expires_at=token_expiry(refresh),
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


@dataclass
class WorkUs2Bundle:
    teacher: User
    leader: User
    member1: User
    member2: User
    left_member: User
    outsider: User
    teacher_client: APIClient
    leader_client: APIClient
    member1_client: APIClient
    member2_client: APIClient
    outsider_client: APIClient
    project: Project
    other_project_state: State
    states: dict[str, State]


@pytest.fixture
def work_us2_bundle(make_user) -> WorkUs2Bundle:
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
        last_name="Do",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )

    today = business_today()
    course = Course.objects.create(
        created_by_id=teacher.pk,
        code=f"WUS2_{uuid4().hex[:5].upper()}",
        name="Dự án phần mềm US2",
    )
    section = ClassSection.objects.create(
        course=course,
        code=f"CLS_{uuid4().hex[:5].upper()}",
        name="Lớp Work US2",
        term="2026-2",
        starts_on=today - timedelta(days=7),
        ends_on=today + timedelta(days=90),
    )
    ClassTeacher.objects.create(class_section=section, user_id=teacher.pk, role="PRIMARY")
    group = StudyGroup.objects.create(class_section=section, name="Nhóm US2")
    for stu, g_role in ((leader, "LEADER"), (member1, "MEMBER"), (member2, "MEMBER")):
        enr = Enrollment.objects.create(class_section=section, user_id=stu.pk)
        GroupMember.objects.create(class_section=section, group=group, enrollment=enr, role=g_role)

    leader_client = _session_client(leader)
    proj_resp = leader_client.post(
        "/api/work/projects/",
        {
            "identifier": f"US2{uuid4().hex[:4].upper()}",
            "name": "Dự án US1-03 & US2-04",
            "description": "Integration test project",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=90)).isoformat(),
            "classroom_group_id": str(group.pk),
        },
        format="json",
        **_idem(),
    )
    assert proj_resp.status_code == 201, proj_resp.content
    project = Project.objects.get(pk=proj_resp.json()["data"]["id"])
    ProjectMember.objects.create(
        project=project,
        user_id=left_member.pk,
        role="MEMBER",
        status="LEFT",
        joined_at=datetime.now(UTC) - timedelta(days=5),
        left_at=datetime.now(UTC) - timedelta(days=1),
    )

    # Ensure distinct states across BACKLOG, UNSTARTED, STARTED, REVIEW, COMPLETED
    states_qs = State.objects.filter(project=project, deleted_at__isnull=True).order_by("sequence")
    states = {s.group: s for s in states_qs}

    # Foreign project state for cross-project transition validation
    foreign_group = StudyGroup.objects.create(class_section=section, name="Nhóm Khác")
    foreign_proj = Project.objects.create(
        identifier=f"FRN{uuid4().hex[:4].upper()}",
        name="Dự án ngoài",
        classroom_group_id=str(foreign_group.pk),
        class_id=str(section.pk),
    )
    foreign_state = State.objects.create(
        project=foreign_proj,
        name="Foreign Done",
        slug="foreign-done",
        color="#22C55E",
        sequence=1000.0,
        group="COMPLETED",
    )

    return WorkUs2Bundle(
        teacher=teacher,
        leader=leader,
        member1=member1,
        member2=member2,
        left_member=left_member,
        outsider=outsider,
        teacher_client=_session_client(teacher),
        leader_client=leader_client,
        member1_client=_session_client(member1),
        member2_client=_session_client(member2),
        outsider_client=_session_client(outsider),
        project=project,
        other_project_state=foreign_state,
        states=states,
    )


@pytest.mark.case_id(
    "TC_US1_03_003",
    "TC_US1_03_015",
    "TC_US1_03_001",
    "TC_US1_03_005",
    "TC_US1_03_007",
    "TC_US1_03_016",
    "TC_US1_03_014",
    "TC_US1_03_019",
    "TC_US1_03_012",
)
def test_us2_01_project_task_creation_validation_permissions_and_audit(
    work_us2_bundle: WorkUs2Bundle,
):
    pid = str(work_us2_bundle.project.pk)
    url = f"/api/work/projects/{pid}/tasks/"
    today = business_today()
    anon = APIClient()

    # TC_US1_03_003: 401 unauth, 404 outsider, 403 teacher, 403 regular member
    assert anon.post(url, {"title": "Anon"}, format="json", **_idem()).status_code == 401
    assert (
        work_us2_bundle.outsider_client.post(
            url, {"title": "Outsider"}, format="json", **_idem()
        ).status_code
        == 404
    )

    teacher_try = work_us2_bundle.teacher_client.post(
        url, {"title": "Teacher"}, format="json", **_idem()
    )
    assert teacher_try.status_code == 403
    assert teacher_try.json()["error"]["code"] == "TEACHER_MUTATION_RESTRICTED"

    member_try = work_us2_bundle.member1_client.post(
        url, {"title": "Member"}, format="json", **_idem()
    )
    assert member_try.status_code == 403
    assert member_try.json()["error"]["code"] == "LEADER_PERMISSION_REQUIRED"

    # TC_US1_03_015, 005, 006: missing Idempotency-Key & input/due_date validation
    assert (
        work_us2_bundle.leader_client.post(
            url, {"title": "No key", "due_date": today.isoformat()}, format="json"
        ).status_code
        == 400
    )
    for bad_payload in [
        {"due_date": today.isoformat()},
        {"title": "", "due_date": today.isoformat()},
        {"title": "Bad date", "due_date": "2026-13-99"},
        {"title": "Neg points", "due_date": today.isoformat(), "story_points": -1},
        {"title": "Missing due"},
        {"title": "Null due", "due_date": None},
        {"title": "Past due", "due_date": (today - timedelta(days=1)).isoformat()},
    ]:
        bad_resp = work_us2_bundle.leader_client.post(url, bad_payload, format="json", **_idem())
        assert bad_resp.status_code == 400, (bad_payload, bad_resp.content)
        assert bad_resp.json()["error"]["code"] == "VALIDATION_ERROR"

    # TC_US1_03_005: outsider or LEFT assignee rejected with 422 MEMBER_NOT_ACTIVE
    for bad_user in (work_us2_bundle.outsider, work_us2_bundle.left_member):
        bad_assign = work_us2_bundle.leader_client.post(
            url,
            {
                "title": "Sai người",
                "due_date": (today + timedelta(days=5)).isoformat(),
                "assignee_ids": [str(bad_user.pk)],
            },
            format="json",
            **_idem(),
        )
        assert bad_assign.status_code == 422
        assert bad_assign.json()["error"]["code"] == "MEMBER_NOT_ACTIVE"

    # TC_US1_03_001, 007, 012, 013: valid creation (XSS cleaned) + replay + list + audit
    create_key = _idem()
    payload = {
        "title": "Xây dựng API tạo công việc",
        "description_html": "<p>Kiểm tra phân quyền</p><script>alert(1)</script>",
        "priority": "HIGH",
        "story_points": 5,
        "due_date": today.isoformat(),
        "assignee_ids": [str(work_us2_bundle.member1.pk)],
    }
    created_resp = work_us2_bundle.leader_client.post(url, payload, format="json", **create_key)
    assert created_resp.status_code == 201, created_resp.content
    task_data = created_resp.json()["data"]
    assert task_data["code"] == f"{work_us2_bundle.project.identifier}-1"
    assert task_data["assignee_ids"] == [str(work_us2_bundle.member1.pk)]
    assert "<script" not in task_data["description_html"].lower()

    replay_resp = work_us2_bundle.leader_client.post(url, payload, format="json", **create_key)
    assert replay_resp.status_code == 201
    assert replay_resp.json()["data"]["id"] == task_data["id"]
    assert Task.objects.filter(project=work_us2_bundle.project).count() == 1

    listed = work_us2_bundle.member1_client.get(url)
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()["data"]] == [task_data["id"]]

    saved_task = Task.objects.get(pk=task_data["id"])
    assert saved_task.created_by_user_id == work_us2_bundle.leader.pk
    assert WorkActivity.objects.filter(task=saved_task, verb="created").exists()
    assert OutboxEvent.objects.filter(
        aggregate_id=saved_task.pk, event_type="task.created"
    ).exists()
    assert OutboxEvent.objects.filter(
        aggregate_id=saved_task.pk, event_type="task.assigned"
    ).exists()


@pytest.mark.case_id(
    "TC_US2_04_001",
    "TC_US2_04_002",
    "TC_US2_04_003",
    "TC_US2_04_004",
    "TC_US2_04_005",
    "TC_US2_04_006",
    "TC_US2_04_007",
    "TC_US2_04_012",
    "TC_US2_04_013",
)
def test_us2_05_task_status_transition_history_and_project_progress(work_us2_bundle: WorkUs2Bundle):
    pid = str(work_us2_bundle.project.pk)
    due = (business_today() + timedelta(days=7)).isoformat()

    # Seed 2 tasks (5 story points each) in UNSTARTED (To Do): Task 1 -> Member1, Task 2 -> Leader
    todo_state_id = str(work_us2_bundle.states["UNSTARTED"].pk)
    t1 = work_us2_bundle.leader_client.post(
        f"/api/work/projects/{pid}/tasks/",
        {
            "title": "Công việc Member1",
            "story_points": 5,
            "due_date": due,
            "state_id": todo_state_id,
            "assignee_ids": [str(work_us2_bundle.member1.pk)],
        },
        format="json",
        **_idem(),
    ).json()["data"]
    t2 = work_us2_bundle.leader_client.post(
        f"/api/work/projects/{pid}/tasks/",
        {
            "title": "Công việc Leader",
            "story_points": 5,
            "due_date": due,
            "state_id": todo_state_id,
            "assignee_ids": [str(work_us2_bundle.leader.pk)],
        },
        format="json",
        **_idem(),
    ).json()["data"]
    assert t2["id"]

    # TC_US2_04_003: states include UNSTARTED, STARTED, COMPLETED
    states_resp = work_us2_bundle.member1_client.get(f"/api/work/projects/{pid}/states/")
    assert states_resp.status_code == 200
    state_by_group = {s["group"]: s for s in states_resp.json()["data"]}
    assert {"UNSTARTED", "STARTED", "COMPLETED"} <= set(state_by_group)

    # TC_US2_04_001: Member1 sees Task 1 in /api/work/me/tasks/; Member2 does not
    m1_tasks = work_us2_bundle.member1_client.get(f"/api/work/me/tasks/?project_id={pid}")
    assert m1_tasks.status_code == 200
    assert [row["id"] for row in m1_tasks.json()["data"]] == [t1["id"]]
    m2_tasks = work_us2_bundle.member2_client.get(f"/api/work/me/tasks/?project_id={pid}")
    assert m2_tasks.status_code == 200
    assert m2_tasks.json()["data"] == []

    # Initial dashboard: 0% completion (0/2 work items, 0/10 points); unsupported filter -> 400
    assert (
        work_us2_bundle.member1_client.get(
            f"/api/work/projects/{pid}/dashboard/?bad_filter=1"
        ).status_code
        == 400
    )
    dash_0 = work_us2_bundle.member1_client.get(f"/api/work/projects/{pid}/dashboard/")
    assert dash_0.status_code == 200
    assert dash_0.json()["data"]["totals"]["completed_work_item_count"] == 0
    assert float(dash_0.json()["data"]["totals"]["completion_percent"]) == 0.0

    # TC_US2_04_005: permission guards (401 anon, 403 unassigned Member2, 404 outsider, 403 Teacher)
    trans_url = f"/api/work/tasks/{t1['id']}/transition/"
    started_id = state_by_group["STARTED"]["id"]
    done_id = state_by_group["COMPLETED"]["id"]
    todo_id = state_by_group["UNSTARTED"]["id"]

    anon = APIClient()
    move_payload = {"expected_version": t1["version"], "target_state_id": started_id}
    assert anon.patch(trans_url, move_payload, format="json").status_code == 401
    assert (
        work_us2_bundle.member2_client.patch(trans_url, move_payload, format="json").status_code
        == 403
    )
    assert (
        work_us2_bundle.outsider_client.patch(trans_url, move_payload, format="json").status_code
        == 404
    )
    t_try = work_us2_bundle.teacher_client.patch(trans_url, move_payload, format="json")
    assert t_try.status_code == 403
    assert t_try.json()["error"]["code"] == "TEACHER_MUTATION_RESTRICTED"

    # TC_US2_04_002: stale version -> 409; foreign state -> 422; To Do -> In Progress -> Done
    assert (
        work_us2_bundle.member1_client.patch(
            trans_url,
            {"expected_version": t1["version"] + 9, "target_state_id": started_id},
            format="json",
        ).status_code
        == 409
    )
    assert (
        work_us2_bundle.member1_client.patch(
            trans_url,
            {
                "expected_version": t1["version"],
                "target_state_id": str(work_us2_bundle.other_project_state.pk),
            },
            format="json",
        ).status_code
        == 422
    )

    to_started = work_us2_bundle.member1_client.patch(
        trans_url, {"expected_version": t1["version"], "target_state_id": started_id}, format="json"
    )
    assert to_started.status_code == 200
    v_started = to_started.json()["data"]["version"]

    # Leader xếp lại vị trí nên phải chỉ định neighbor; thiếu neighbor khi cột To Do còn t2 -> 409
    assert (
        work_us2_bundle.leader_client.patch(
            trans_url, {"expected_version": v_started, "target_state_id": todo_id}, format="json"
        ).status_code
        == 409
    )

    # TC_US2_04_004: kanban reflects In Progress
    kanban = work_us2_bundle.member1_client.get(f"/api/work/projects/{pid}/kanban/")
    assert kanban.status_code == 200
    started_col = next(c for c in kanban.json()["data"]["columns"] if c["state_id"] == started_id)
    assert [item["id"] for item in started_col["tasks"]] == [t1["id"]]

    # Transition In Progress -> Done (COMPLETED)
    to_done = work_us2_bundle.member1_client.patch(
        trans_url, {"expected_version": v_started, "target_state_id": done_id}, format="json"
    )
    assert to_done.status_code == 200
    v_done = to_done.json()["data"]["version"]

    detail_done = work_us2_bundle.member1_client.get(f"/api/work/tasks/{t1['id']}/?expand=state")
    assert detail_done.status_code == 200
    assert detail_done.json()["data"]["state"]["group"] == "COMPLETED"
    assert detail_done.json()["data"]["completed_at"] is not None

    # TC_US2_04_012: completed excluded from default /me/tasks/ unless include_completed=true
    assert (
        work_us2_bundle.member1_client.get(f"/api/work/me/tasks/?project_id={pid}").json()["data"]
        == []
    )
    with_done = work_us2_bundle.member1_client.get(
        f"/api/work/me/tasks/?project_id={pid}&include_completed=true"
    )
    assert [row["id"] for row in with_done.json()["data"]] == [t1["id"]]

    # TC_US2_04_006 & TC_US2_04_013: activities & outbox recorded with timestamps
    acts = work_us2_bundle.member1_client.get(f"/api/work/tasks/{t1['id']}/activities/")
    assert acts.status_code == 200
    state_changes = [a for a in acts.json()["data"] if a["field"] == "state_id"]
    assert len(state_changes) >= 2
    assert all(a["created_at"] for a in state_changes)
    assert OutboxEvent.objects.filter(
        aggregate_id=t1["id"], event_type="task.transitioned"
    ).exists()

    # TC_US2_04_007: progress -> 50% (1/2, 5/10 pts), then Leader reverts Done -> In Progress (0%)
    dash_50 = work_us2_bundle.member1_client.get(f"/api/work/projects/{pid}/dashboard/")
    assert dash_50.status_code == 200
    totals_50 = dash_50.json()["data"]["totals"]
    assert totals_50["completed_work_item_count"] == 1
    assert totals_50["completed_estimate_points"] == 5
    assert float(totals_50["completion_percent"]) == 50.0

    reopen = work_us2_bundle.leader_client.patch(
        trans_url, {"expected_version": v_done, "target_state_id": started_id}, format="json"
    )
    assert reopen.status_code == 200
    dash_reverted = work_us2_bundle.member1_client.get(f"/api/work/projects/{pid}/dashboard/")
    assert dash_reverted.json()["data"]["totals"]["completed_work_item_count"] == 0
    assert float(dash_reverted.json()["data"]["totals"]["completion_percent"]) == 0.0
