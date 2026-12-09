"""Integration security tests for RBAC/ABAC, IDOR/BOLA, SQLi, AI boundaries, and errors."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AccountStatus, GlobalRoleCode
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.groups.models import GroupMember, StudyGroup
from apps.projects.models import Project, State
from apps.tasks.models import Task
from apps.tasks.services.creation import create_tasks_locked
from tests.fixtures.ai_plans import FakeChatPlans

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _login_client(user) -> APIClient:
    auth_client = APIClient()
    reply = auth_client.post(
        "/api/auth/login",
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
        secure=True,
    )
    assert reply.status_code == 200, reply.content
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {reply.json()['data']['access']}")
    return client


@pytest.fixture
def sec_topology(make_user):
    teacher_1 = make_user(roles=(GlobalRoleCode.TEACHER,), first_name="GiangVien", last_name="Mot")
    teacher_2 = make_user(roles=(GlobalRoleCode.TEACHER,), first_name="GiangVien", last_name="Hai")
    admin = make_user(roles=(GlobalRoleCode.SYSTEM_ADMIN,), first_name="QuanTri", last_name="Vien")
    leader_a = make_user(roles=(GlobalRoleCode.STUDENT,), first_name="Truong", last_name="NhomA")
    member_a1 = make_user(roles=(GlobalRoleCode.STUDENT,), first_name="Thanh", last_name="VienA1")
    member_a2 = make_user(roles=(GlobalRoleCode.STUDENT,), first_name="Thanh", last_name="VienA2")
    leader_b = make_user(roles=(GlobalRoleCode.STUDENT,), first_name="Truong", last_name="NhomB")
    outsider = make_user(roles=(GlobalRoleCode.STUDENT,), first_name="Nguoi", last_name="Ngoai")

    clients = {
        "teacher_1": _login_client(teacher_1),
        "teacher_2": _login_client(teacher_2),
        "admin": _login_client(admin),
        "leader_a": _login_client(leader_a),
        "member_a1": _login_client(member_a1),
        "member_a2": _login_client(member_a2),
        "leader_b": _login_client(leader_b),
        "outsider": _login_client(outsider),
    }

    today = timezone.localdate()
    course = Course.objects.create(code=f"SEC{uuid4().hex[:5].upper()}", name="Bao mat phan mem")
    section_1 = ClassSection.objects.create(
        course=course,
        code=f"S1{uuid4().hex[:6].upper()}",
        name="Lop Bao Mat S1",
        term="2026-2027-HK1",
        starts_on=today - timedelta(days=5),
        ends_on=today + timedelta(days=90),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    section_2 = ClassSection.objects.create(
        course=course,
        code=f"S2{uuid4().hex[:6].upper()}",
        name="Lop Bao Mat S2",
        term="2026-2027-HK1",
        starts_on=today - timedelta(days=5),
        ends_on=today + timedelta(days=90),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    ct1 = ClassTeacher.objects.create(
        class_section=section_1, user_id=teacher_1.id, role="PRIMARY", status="ACTIVE"
    )
    ClassTeacher.objects.create(
        class_section=section_2, user_id=teacher_2.id, role="PRIMARY", status="ACTIVE"
    )

    group_a = StudyGroup.objects.create(
        class_section=section_1, name="Nhom A", status="ACTIVE", source_version=1
    )
    group_b = StudyGroup.objects.create(
        class_section=section_2, name="Nhom B", status="ACTIVE", source_version=1
    )

    for usr, role in ((leader_a, "LEADER"), (member_a1, "MEMBER"), (member_a2, "MEMBER")):
        enr = Enrollment.objects.create(
            class_section=section_1, user_id=usr.id, status="ACTIVE", source="TEACHER"
        )
        GroupMember.objects.create(
            class_section=section_1, group=group_a, enrollment=enr, role=role, status="ACTIVE"
        )

    enr_b = Enrollment.objects.create(
        class_section=section_2, user_id=leader_b.id, status="ACTIVE", source="TEACHER"
    )
    GroupMember.objects.create(
        class_section=section_2, group=group_b, enrollment=enr_b, role="LEADER", status="ACTIVE"
    )

    proj_a_resp = clients["leader_a"].post(
        "/api/work/projects/",
        {
            "identifier": f"SA{uuid4().hex[:5].upper()}",
            "name": "Du An Bi Mat Alpha",
            "description": "Du an nhom A",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=45)).isoformat(),
            "classroom_group_id": str(group_a.id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"sec-proj-a-{uuid4().hex}",
    )
    assert proj_a_resp.status_code == 201, proj_a_resp.content
    project_a = Project.objects.get(pk=proj_a_resp.json()["data"]["id"])

    todo = State.objects.filter(project=project_a, is_default=True).first()
    [task_a2] = create_tasks_locked(
        project_a,
        leader_a,
        [
            {
                "title": "Task giao cho Member A2",
                "state_id": todo.id,
                "due_date": today + timedelta(days=10),
                "story_points": 3,
                "assignee_ids": [member_a2.id],
            }
        ],
    )

    return {
        "users": {
            "teacher_1": teacher_1,
            "teacher_2": teacher_2,
            "admin": admin,
            "leader_a": leader_a,
            "member_a1": member_a1,
            "member_a2": member_a2,
            "leader_b": leader_b,
            "outsider": outsider,
        },
        "clients": clients,
        "section_1": section_1,
        "section_2": section_2,
        "class_teacher_1": ct1,
        "project_a": project_a,
        "task_a2": task_a2,
    }


@pytest.mark.case_id("TC_SEC02_001")
def test_unauthenticated_requests_are_rejected_without_leaking_data(sec_topology):
    anon = APIClient()
    project_id = sec_topology["project_a"].id
    for path in (
        "/api/auth/users/me",
        "/api/classroom/classes/",
        "/api/work/projects/",
        f"/api/work/projects/{project_id}/",
    ):
        resp = anon.get(path, secure=True)
        assert resp.status_code == 401
        assert "Du An Bi Mat Alpha" not in resp.content.decode()


@pytest.mark.case_id("TC_SEC02_003", "TC_SEC02_004")
def test_idor_isolation_across_projects_and_classes(sec_topology):
    project_a = sec_topology["project_a"]
    task_a2 = sec_topology["task_a2"]
    section_1 = sec_topology["section_1"]

    # TC_SEC02_003: member of Project B cannot read/update Project A or its tasks
    leader_b = sec_topology["clients"]["leader_b"]
    for url in (
        f"/api/work/projects/{project_a.id}/",
        f"/api/work/projects/{project_a.id}/tasks/",
        f"/api/work/tasks/{task_a2.id}/",
    ):
        resp = leader_b.get(url, secure=True)
        assert resp.status_code in (403, 404)
        assert project_a.name not in resp.content.decode()
    patch_b = leader_b.patch(
        f"/api/work/projects/{project_a.id}/",
        {"name": "Hijacked", "expected_version": project_a.version},
        format="json",
        secure=True,
    )
    assert patch_b.status_code in (403, 404)
    assert project_a.name not in patch_b.content.decode()

    # TC_SEC02_004: unenrolled student cannot view class details or groups of Section 1
    outsider = sec_topology["clients"]["outsider"]
    for url in (
        f"/api/classroom/classes/{section_1.id}/",
        f"/api/classroom/classes/{section_1.id}/groups/",
    ):
        resp = outsider.get(url, secure=True)
        assert resp.status_code in (403, 404)
        assert "Nhom A" not in resp.content.decode()


@pytest.mark.case_id("TC_SEC02_006", "TC_SEC02_007")
def test_bfla_regular_member_blocked_from_leader_and_unassigned_task_actions(sec_topology):
    project_a = sec_topology["project_a"]
    task_a2 = sec_topology["task_a2"]
    member_a1 = sec_topology["clients"]["member_a1"]

    # TC_SEC02_006: MEMBER cannot create project tasks or update project settings
    create_task = member_a1.post(
        f"/api/work/projects/{project_a.id}/tasks/",
        {
            "title": "Unauthorized Task",
            "due_date": (timezone.localdate() + timedelta(days=3)).isoformat(),
        },
        format="json",
        secure=True,
    )
    assert create_task.status_code == 403

    patch_proj = member_a1.patch(
        f"/api/work/projects/{project_a.id}/",
        {"name": "Member Renamed", "expected_version": project_a.version},
        format="json",
        secure=True,
    )
    assert patch_proj.status_code == 403

    # TC_SEC02_007: MEMBER A1 cannot block Task assigned solely to MEMBER A2
    block_other = member_a1.patch(
        f"/api/work/tasks/{task_a2.id}/block/",
        {"blocked_reason": "Cố chặn việc người khác", "expected_version": task_a2.version},
        format="json",
        secure=True,
    )
    assert block_other.status_code == 403
    task_a2.refresh_from_db()
    assert task_a2.is_blocked is False


@pytest.mark.case_id("TC_SEC02_009", "TC_SEC02_010")
def test_teacher_isolation_and_revocation_of_teacher_assignment(sec_topology):
    section_1 = sec_topology["section_1"]
    project_a = sec_topology["project_a"]
    teacher_2 = sec_topology["clients"]["teacher_2"]
    teacher_1 = sec_topology["clients"]["teacher_1"]
    ct1 = sec_topology["class_teacher_1"]

    # TC_SEC02_009: Teacher 2 cannot read, issue join-code, or inspect projects in Section 1
    assert teacher_2.get(f"/api/classroom/classes/{section_1.id}/", secure=True).status_code in (
        403,
        404,
    )
    assert teacher_2.post(
        f"/api/classroom/classes/{section_1.id}/join-code/",
        {"version": section_1.version, "enabled": True},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"t2-code-{uuid4().hex}",
        secure=True,
    ).status_code in (403, 404)
    assert teacher_2.get(f"/api/work/projects/{project_a.id}/", secure=True).status_code in (
        403,
        404,
    )

    # TC_SEC02_010: Teacher 1 loses access immediately after leaving class assignment
    assert teacher_1.get(f"/api/classroom/classes/{section_1.id}/", secure=True).status_code == 200
    ct1.status = "LEFT"
    ct1.left_at = timezone.now()
    ct1.save(update_fields=["status", "left_at"])
    assert teacher_1.post(
        f"/api/classroom/classes/{section_1.id}/join-code/",
        {"version": section_1.version, "enabled": True},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"t1-revoked-{uuid4().hex}",
        secure=True,
    ).status_code in (403, 404)


@pytest.mark.case_id("TC_SEC02_011", "TC_SEC02_012")
def test_admin_cannot_self_demote_or_read_arbitrary_work_projects(sec_topology):
    admin = sec_topology["users"]["admin"]
    admin_client = sec_topology["clients"]["admin"]
    project_a = sec_topology["project_a"]

    # TC_SEC02_011: Admin cannot revoke own SYSTEM_ADMIN role or suspend self
    self_demote = admin_client.delete(
        f"/api/auth/admin/users/{admin.pk}/roles",
        {"role_code": GlobalRoleCode.SYSTEM_ADMIN},
        format="json",
        secure=True,
    )
    assert self_demote.status_code == 400
    assert self_demote.json()["error"]["code"] == "CANNOT_REVOKE_OWN_ADMIN_ROLE"

    self_suspend = admin_client.patch(
        f"/api/auth/admin/users/{admin.pk}/status",
        {"status": AccountStatus.SUSPENDED, "reason": "Self lock"},
        format="json",
        secure=True,
    )
    assert self_suspend.status_code == 400
    assert self_suspend.json()["error"]["code"] == "CANNOT_SUSPEND_SELF"

    # TC_SEC02_012: Admin is not automatically a member/teacher of Project A
    work_read = admin_client.get(f"/api/work/projects/{project_a.id}/", secure=True)
    assert work_read.status_code in (403, 404)
    assert project_a.name not in work_read.content.decode()


@pytest.mark.case_id("TC_SEC02_015")
def test_internal_ai_endpoint_rejects_missing_or_wrong_service_key(sec_topology):
    project_a = sec_topology["project_a"]
    leader_a = sec_topology["clients"]["leader_a"]
    url = f"/api/v1/internal/ai/targets/project/{project_a.id}/authorize"

    with override_settings(AI_WORK_SERVICE_KEY="a" * 40):
        no_key = leader_a.post(url, {"intent": "chat_context"}, format="json", secure=True)
        assert no_key.status_code in (401, 403)

        bad_key = leader_a.post(
            url,
            {"intent": "chat_context"},
            format="json",
            HTTP_X_SERVICE_KEY="wrong-service-key",
            secure=True,
        )
        assert bad_key.status_code in (401, 403)


@pytest.mark.case_id(
    "TC_SEC04_006", "TC_SEC04_007", "TC_SEC04_008", "TC_SEC04_010", "TC_SEC04_013", "TC_SEC05_008"
)
def test_mass_assignment_sqli_ai_apply_authz_and_error_leakage_hygiene(sec_topology):
    project_a = sec_topology["project_a"]
    member_a1 = sec_topology["clients"]["member_a1"]
    teacher_1 = sec_topology["clients"]["teacher_1"]
    leader_a = sec_topology["clients"]["leader_a"]

    # TC_SEC04_006: Mass assignment on /api/auth/users/me
    overpost = member_a1.patch(
        "/api/auth/users/me",
        {"first_name": "Updated", "roles": ["SYSTEM_ADMIN"], "is_superuser": True},
        format="json",
        secure=True,
    )
    assert overpost.status_code == 400
    assert overpost.json()["error"]["code"] == "VALIDATION_ERROR"

    # TC_SEC04_007: SQLi payloads in search & join_code never cause 500 or leak SQL
    for sqli in ("' OR '1'='1", "'; DROP TABLE tasks;--", '" UNION SELECT NULL--'):
        search_resp = teacher_1.get(f"/api/auth/users/search?q={sqli}", secure=True)
        assert search_resp.status_code < 500
        assert "SQL" not in search_resp.content.decode()
        join_resp = member_a1.post(
            "/api/classroom/classes/join/",
            {"join_code": sqli},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"sqli-{uuid4().hex}",
            secure=True,
        )
        assert 400 <= join_resp.status_code < 500
        assert "SELECT" not in join_resp.content.decode()

    # TC_SEC04_008: deep nested JSON rejected cleanly by StrictJSONParser
    deep_json = "[" * 105 + "1" + "]" * 105
    deep_resp = leader_a.post(
        f"/api/work/projects/{project_a.id}/tasks/",
        data=deep_json,
        content_type="application/json",
        secure=True,
    )
    assert deep_resp.status_code == 400

    # TC_SEC04_010: regular MEMBER cannot bypass Work authorization on AI chat-plan apply
    FakeChatPlans.reset()
    before_count = Task.objects.filter(project=project_a).count()
    with override_settings(AI_CHAT_PLAN_ADAPTER="tests.fixtures.ai_plans.FakeChatPlans"):
        apply_resp = member_a1.post(
            f"/api/work/projects/{project_a.id}/chat-plans/apply/",
            {"plan_id": str(uuid4()), "version": 1, "digest": "a" * 64},
            format="json",
            HTTP_IDEMPOTENCY_KEY=f"ai-sec-{uuid4().hex}",
            secure=True,
        )
        assert apply_resp.status_code in (403, 404, 422)
    assert Task.objects.filter(project=project_a).count() == before_count

    # TC_SEC04_013 & TC_SEC05_008: error envelopes never echo bearer token or internal stack traces
    canary_client = APIClient()
    canary_token = "canary-bearer-secret-xyz987"
    canary_client.credentials(HTTP_AUTHORIZATION=f"Bearer {canary_token}")
    err_resp = canary_client.get(f"/api/work/projects/{project_a.id}/", secure=True)
    assert err_resp.status_code == 401
    err_text = err_resp.content.decode()
    assert canary_token not in err_text
    for forbidden in ("Traceback", "PostgreSQL", "Django", "SELECT "):
        assert forbidden not in err_text
