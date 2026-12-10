"""Integration tests for US1-04 joining groups by invite code and member management."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User, UserSession
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.groups.models import GroupMember, StudyGroup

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
        user_agent="pytest-classroom-btl",
        expires_at=token_expiry(refresh),
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


def _setup_course_and_class(
    teacher_client: APIClient, *, group_max_size: int = 2
) -> tuple[str, dict]:
    course_resp = teacher_client.post(
        "/api/classroom/courses/",
        {"code": f"CS{uuid4().hex[:5].upper()}", "name": "Kiểm thử BTL"},
        format="json",
        **_idem(),
    )
    assert course_resp.status_code == 201, course_resp.content
    course_id = course_resp.json()["data"]["id"]

    today = datetime.now(UTC).date()
    cls_resp = teacher_client.post(
        "/api/classroom/classes/",
        {
            "course_id": course_id,
            "code": f"CL{uuid4().hex[:5].upper()}",
            "name": "Lớp Kiểm thử",
            "term": "2026-1",
            "starts_on": today.isoformat(),
            "ends_on": (today + timedelta(days=90)).isoformat(),
            "group_min_size": 1,
            "group_max_size": group_max_size,
        },
        format="json",
        **_idem(),
    )
    assert cls_resp.status_code == 201, cls_resp.content
    cls_data = cls_resp.json()["data"]

    code_resp = teacher_client.post(
        f"/api/classroom/classes/{cls_data['id']}/join-code/",
        {"version": cls_data["version"], "enabled": True},
        format="json",
        **_idem(),
    )
    assert code_resp.status_code == 200, code_resp.content
    return code_resp.json()["data"]["code"], cls_data


@pytest.mark.case_id(
    "TC_US1_04_001",
    "TC_US1_04_002",
    "TC_US1_04_003",
    "TC_US1_04_004",
    "TC_US1_04_006",
    "TC_US1_04_007",
    "TC_US1_04_008",
    "TC_US1_04_009",
    "TC_US1_04_011",
    "TC_US1_04_012",
)
@pytest.mark.django_db
def test_us05_join_group_by_invite_code_full_rules_and_project_access(make_user):
    teacher = make_user(roles=("TEACHER",), first_name="Giao", last_name="Vien")
    leader_a = make_user(
        roles=("STUDENT",),
        first_name="An",
        last_name="Le",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    leader_b = make_user(
        roles=("STUDENT",),
        first_name="Bao",
        last_name="Tran",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    student2 = make_user(
        roles=("STUDENT",),
        first_name="Cuong",
        last_name="Pham",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    student3 = make_user(
        roles=("STUDENT",),
        first_name="Dung",
        last_name="Ho",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    unenrolled = make_user(
        roles=("STUDENT",),
        first_name="Khach",
        last_name="Ngoai",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )

    t_client = _session_client(teacher)
    la_client = _session_client(leader_a)
    lb_client = _session_client(leader_b)
    s2_client = _session_client(student2)
    s3_client = _session_client(student3)
    un_client = _session_client(unenrolled)

    class_code, cls_data = _setup_course_and_class(t_client, group_max_size=2)
    class_id = cls_data["id"]

    # Enroll leader_a, leader_b, student2, student3 (NOT unenrolled)
    for client in (la_client, lb_client, s2_client, s3_client):
        enr = client.post(
            "/api/classroom/classes/join/",
            {"code": class_code},
            format="json",
            **_idem(),
        )
        assert enr.status_code == 201, enr.content

    # Create Group A and Group B, and issue invite codes
    grp_a = la_client.post(
        "/api/classroom/groups/",
        {"class_id": class_id, "name": "Nhóm A"},
        format="json",
        **_idem(),
    )
    assert grp_a.status_code == 201, grp_a.content
    grp_a_data = grp_a.json()["data"]

    grp_b = lb_client.post(
        "/api/classroom/groups/",
        {"class_id": class_id, "name": "Nhóm B"},
        format="json",
        **_idem(),
    )
    assert grp_b.status_code == 201, grp_b.content
    grp_b_data = grp_b.json()["data"]

    invite_a = la_client.post(
        f"/api/classroom/groups/{grp_a_data['id']}/invite-code/",
        {"version": grp_a_data["source_version"], "enabled": True},
        format="json",
        **_idem(),
    )
    assert invite_a.status_code == 200, invite_a.content
    code_a = invite_a.json()["data"]["code"]

    invite_b = lb_client.post(
        f"/api/classroom/groups/{grp_b_data['id']}/invite-code/",
        {"version": grp_b_data["source_version"], "enabled": True},
        format="json",
        **_idem(),
    )
    assert invite_b.status_code == 200, invite_b.content
    code_b = invite_b.json()["data"]["code"]

    # Link a Work Project to Group A so we verify AC 3 cross-domain read access
    today = datetime.now(UTC).date()
    proj_resp = la_client.post(
        "/api/work/projects/",
        {
            "identifier": f"GA{uuid4().hex[:5].upper()}",
            "name": "Dự án Nhóm A",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=30)).isoformat(),
            "classroom_group_id": grp_a_data["id"],
        },
        format="json",
        **_idem(),
    )
    assert proj_resp.status_code == 201, proj_resp.content
    project_a_id = proj_resp.json()["data"]["id"]

    # TC_US1_04_001: Unauthenticated -> 401
    anon_client = APIClient()
    assert (
        anon_client.post(
            "/api/classroom/groups/join/", {"code": code_a}, format="json", **_idem()
        ).status_code
        == 401
    )

    # TC_US1_04_002: Teacher role -> 403
    assert (
        t_client.post(
            "/api/classroom/groups/join/", {"code": code_a}, format="json", **_idem()
        ).status_code
        == 403
    )

    # TC_US1_04_012: Missing or invalid Idempotency-Key -> 400
    assert (
        s2_client.post("/api/classroom/groups/join/", {"code": code_a}, format="json").status_code
        == 400
    )
    assert (
        s2_client.post(
            "/api/classroom/groups/join/",
            {"code": code_a},
            format="json",
            **_idem("not-a-uuid"),
        ).status_code
        == 400
    )

    # TC_US1_04_004: Non-existent code -> 404
    assert (
        s2_client.post(
            "/api/classroom/groups/join/",
            {"code": "MA-KHONG-TON-TAI"},
            format="json",
            **_idem(),
        ).status_code
        == 404
    )

    # TC_US1_04_007: Unenrolled student cannot join -> 403/404
    unenrolled_resp = un_client.post(
        "/api/classroom/groups/join/", {"code": code_a}, format="json", **_idem()
    )
    assert unenrolled_resp.status_code in (403, 404)

    # TC_US1_04_003 & TC_US1_04_011: student2 joins Group A + idempotency replay + new key duplicate
    join_key = _idem()
    joined = s2_client.post(
        "/api/classroom/groups/join/", {"code": code_a}, format="json", **join_key
    )
    assert joined.status_code == 201, joined.content
    assert (
        GroupMember.objects.filter(
            group_id=grp_a_data["id"], enrollment__user_id=student2.pk, status="ACTIVE"
        ).count()
        == 1
    )

    # Same key replays 201 without creating a duplicate member row
    replayed = s2_client.post(
        "/api/classroom/groups/join/", {"code": code_a}, format="json", **join_key
    )
    assert replayed.status_code == 201
    assert (
        GroupMember.objects.filter(
            group_id=grp_a_data["id"], enrollment__user_id=student2.pk, status="ACTIVE"
        ).count()
        == 1
    )

    # New key for same group -> 409 ALREADY_IN_GROUP, still 1 member row
    dup_new_key = s2_client.post(
        "/api/classroom/groups/join/", {"code": code_a}, format="json", **_idem()
    )
    assert dup_new_key.status_code == 409
    assert dup_new_key.json()["error"]["code"] == "ALREADY_IN_GROUP"

    # TC_US1_04_003: student2 can read the linked Work project
    proj_read = s2_client.get(f"/api/work/projects/{project_a_id}/")
    assert proj_read.status_code == 200

    # TC_US1_04_008: student2 already in Group A cannot join Group B in same class -> 409
    other_grp = s2_client.post(
        "/api/classroom/groups/join/", {"code": code_b}, format="json", **_idem()
    )
    assert other_grp.status_code == 409
    assert other_grp.json()["error"]["code"] == "ALREADY_IN_GROUP"

    # TC_US1_04_009: Group A is now at 2/2 max size -> student3 gets 409 GROUP_FULL
    full_grp = s3_client.post(
        "/api/classroom/groups/join/", {"code": code_a}, format="json", **_idem()
    )
    assert full_grp.status_code == 409
    assert full_grp.json()["error"]["code"] == "GROUP_FULL"

    # TC_US1_04_006: Expired invite code on Group B -> student3 gets 409 ACCESS_CODE_EXPIRED
    StudyGroup.objects.filter(pk=grp_b_data["id"]).update(
        invite_expires_at=datetime.now(UTC) - timedelta(minutes=1)
    )
    expired = s3_client.post(
        "/api/classroom/groups/join/", {"code": code_b}, format="json", **_idem()
    )
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "ACCESS_CODE_EXPIRED"


@pytest.mark.django_db
def test_group_member_profile_responsibility_and_adjustment_guards(make_user):
    teacher = make_user(roles=("TEACHER",), first_name="Co", last_name="Giao")
    leader = make_user(
        roles=("STUDENT",),
        first_name="Truong",
        last_name="Nhom",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    member = make_user(
        roles=("STUDENT",),
        first_name="Thanh",
        last_name="Vien",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    outsider = make_user(
        roles=("STUDENT",),
        first_name="Ngoai",
        last_name="Cuoc",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )

    t_client = _session_client(teacher)
    l_client = _session_client(leader)
    m_client = _session_client(member)
    o_client = _session_client(outsider)

    class_code, cls_data = _setup_course_and_class(t_client, group_max_size=4)
    class_id = cls_data["id"]

    for client in (l_client, m_client):
        assert (
            client.post(
                "/api/classroom/classes/join/", {"code": class_code}, format="json", **_idem()
            ).status_code
            == 201
        )

    grp = l_client.post(
        "/api/classroom/groups/",
        {"class_id": class_id, "name": "Nhóm Profile"},
        format="json",
        **_idem(),
    )
    assert grp.status_code == 201, grp.content
    grp_data = grp.json()["data"]
    grp_id = grp_data["id"]

    inv = l_client.post(
        f"/api/classroom/groups/{grp_id}/invite-code/",
        {"version": grp_data["source_version"], "enabled": True},
        format="json",
        **_idem(),
    )
    assert inv.status_code == 200
    assert (
        m_client.post(
            "/api/classroom/groups/join/",
            {"code": inv.json()["data"]["code"]},
            format="json",
            **_idem(),
        ).status_code
        == 201
    )

    # Member updates own skills & responsibility; empty payload rejected; outsider -> 404
    me_ok = m_client.patch(
        f"/api/classroom/groups/{grp_id}/members/me/",
        {"skills": ["Django", "Pytest"], "responsibility": "Backend & Kiểm thử"},
        format="json",
    )
    assert me_ok.status_code == 200
    assert me_ok.json()["data"]["responsibility"] == "Backend & Kiểm thử"

    assert (
        m_client.patch(f"/api/classroom/groups/{grp_id}/members/me/", {}, format="json").status_code
        == 400
    )
    assert (
        o_client.patch(
            f"/api/classroom/groups/{grp_id}/members/me/",
            {"responsibility": "Fake"},
            format="json",
        ).status_code
        == 404
    )

    # Leader updates member responsibility; regular member -> 403
    resp_ok = l_client.patch(
        f"/api/classroom/groups/{grp_id}/members/{member.pk}/",
        {"responsibility": "API & Integration"},
        format="json",
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["data"]["responsibility"] == "API & Integration"

    assert (
        m_client.patch(
            f"/api/classroom/groups/{grp_id}/members/{leader.pk}/",
            {"responsibility": "Không hợp lệ"},
            format="json",
        ).status_code
        == 403
    )

    # Teacher adjust-member: same-group no-op, missing successor 409, valid transfer + replay
    same_grp = t_client.post(
        f"/api/classroom/classes/{class_id}/adjust-member/",
        {"user_id": str(member.pk), "target_group_id": grp_id, "reason": "Giữ nguyên"},
        format="json",
        **_idem(),
    )
    assert same_grp.status_code == 200

    missing_succ = t_client.post(
        f"/api/classroom/classes/{class_id}/adjust-member/",
        {"user_id": str(leader.pk), "target_group_id": None, "reason": "Tách trưởng nhóm"},
        format="json",
        **_idem(),
    )
    assert missing_succ.status_code == 409
    assert missing_succ.json()["error"]["code"] == "LEADER_SUCCESSOR_REQUIRED"

    adj_key = _idem()
    adj_ok = t_client.post(
        f"/api/classroom/classes/{class_id}/adjust-member/",
        {
            "user_id": str(leader.pk),
            "target_group_id": None,
            "successor_user_id": str(member.pk),
            "reason": "Chuyển nhóm",
        },
        format="json",
        **adj_key,
    )
    assert adj_ok.status_code == 200
    assert (
        t_client.post(
            f"/api/classroom/classes/{class_id}/adjust-member/",
            {
                "user_id": str(leader.pk),
                "target_group_id": None,
                "successor_user_id": str(member.pk),
                "reason": "Chuyển nhóm",
            },
            format="json",
            **adj_key,
        ).status_code
        == 200
    )

    # Member (now sole leader) leaves with dissolve_if_sole_member=True -> group archived;
    # calling leave again after leaving returns 404 (not active member), whereas
    # leader-initiated remove-member / transfer-leader still replays via receipt.
    latest_ver = StudyGroup.objects.get(pk=grp_id).source_version
    leave_key = _idem()
    left = m_client.post(
        f"/api/classroom/groups/{grp_id}/leave/",
        {"version": latest_ver, "reason": "Hoàn thành", "dissolve_if_sole_member": True},
        format="json",
        **leave_key,
    )
    assert left.status_code == 200
    assert (
        m_client.post(
            f"/api/classroom/groups/{grp_id}/leave/",
            {"version": latest_ver, "reason": "Hoàn thành", "dissolve_if_sole_member": True},
            format="json",
            **leave_key,
        ).status_code
        == 404
    )

    # Archived group guards on member endpoints + outsider leave -> 404
    assert (
        o_client.post(
            f"/api/classroom/groups/{grp_id}/leave/",
            {"version": latest_ver, "reason": "Ngoài nhóm"},
            format="json",
            **_idem(),
        ).status_code
        == 404
    )
    StudyGroup.objects.filter(pk=grp_id).update(status="ARCHIVED")
    GroupMember.objects.filter(group_id=grp_id, enrollment__user_id=member.pk).update(
        status="ACTIVE", left_at=None, role="LEADER"
    )
    assert (
        m_client.patch(
            f"/api/classroom/groups/{grp_id}/members/me/",
            {"responsibility": "Archived"},
            format="json",
        ).status_code
        == 409
    )
    assert (
        m_client.patch(
            f"/api/classroom/groups/{grp_id}/members/{member.pk}/",
            {"responsibility": "Archived"},
            format="json",
        ).status_code
        == 409
    )
    assert (
        m_client.post(
            f"/api/classroom/groups/{grp_id}/leave/",
            {"version": latest_ver + 1, "reason": "Archived"},
            format="json",
            **_idem(),
        ).status_code
        == 409
    )
