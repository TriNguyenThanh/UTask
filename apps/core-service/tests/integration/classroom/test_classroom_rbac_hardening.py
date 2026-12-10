"""PostgreSQL integration regression tests for Classroom RBAC hardening."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import AccountStatus, User, UserGlobalRole, UserSession
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.courses.views.enrollments import ClassJoinView
from apps.groups.models import GroupMember, GroupProjectLink, StudyGroup
from apps.groups.services.project_links import link_project
from apps.groups.views.members import GroupJoinView
from common.errors import CoreAPIError

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

CLASSES_API = "/api/classroom/classes/"
GROUPS_API = "/api/classroom/groups/"
REMOVE_MEMBER_SUFFIX = "/remove-member/"
CO_TEACHER_ROLE = "CO_TEACHER"


def _idem() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": str(uuid4())}


def _client_for(user: User) -> APIClient:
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
        user_agent="pytest-classroom-rbac",
        expires_at=token_expiry(refresh),
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


def test_student_leader_cannot_bypass_grouping_locked_or_self_remove(make_user):
    teacher = make_user(roles=("TEACHER",))
    leader = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    member = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")

    today = timezone.localdate()
    course = Course.objects.create(
        created_by_id=teacher.pk, code=f"CL{uuid4().hex[:5].upper()}", name="SE"
    )
    section = ClassSection.objects.create(
        course=course,
        code=f"SEC{uuid4().hex[:5].upper()}",
        name="Lớp Khóa Nhóm",
        term="2026-1",
        starts_on=today - timedelta(days=5),
        ends_on=today + timedelta(days=90),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    ClassTeacher.objects.create(
        class_section=section, user_id=teacher.pk, role="PRIMARY", status="ACTIVE"
    )
    group = StudyGroup.objects.create(class_section=section, name="Nhóm Khóa", status="ACTIVE")
    for usr, role in ((leader, "LEADER"), (member, "MEMBER")):
        enr = Enrollment.objects.create(
            class_section=section, user_id=usr.pk, status="ACTIVE", source="TEACHER"
        )
        GroupMember.objects.create(
            class_section=section, group=group, enrollment=enr, role=role, status="ACTIVE"
        )

    t_client = _client_for(teacher)
    l_client = _client_for(leader)

    # Even during FORMING, student LEADER cannot self-target remove-member.
    self_rm = l_client.post(
        f"{GROUPS_API}{group.pk}{REMOVE_MEMBER_SUFFIX}",
        {
            "version": group.source_version,
            "user_id": str(leader.pk),
            "reason": "Tự loại",
            "dissolve_if_sole_member": True,
        },
        format="json",
        **_idem(),
    )
    assert self_rm.status_code == 400
    assert self_rm.json()["error"]["code"] == "INVALID_OPERATION"

    # Teacher locks grouping -> student LEADER is blocked on ARCHIVED and remove-member.
    locked = t_client.post(
        f"{CLASSES_API}{section.pk}/lock-grouping/",
        {"version": section.version, "force": True},
        format="json",
        **_idem(),
    )
    assert locked.status_code == 200

    arch_denied = l_client.patch(
        f"{GROUPS_API}{group.pk}/",
        {"version": group.source_version, "status": "ARCHIVED", "reason": "Tự giải tán"},
        format="json",
        **_idem(),
    )
    assert arch_denied.status_code == 409
    assert arch_denied.json()["error"]["code"] == "GROUPING_LOCKED"

    rm_denied = l_client.post(
        f"{GROUPS_API}{group.pk}{REMOVE_MEMBER_SUFFIX}",
        {"version": group.source_version, "user_id": str(member.pk), "reason": "Loại sau khóa"},
        format="json",
        **_idem(),
    )
    assert rm_denied.status_code == 409
    assert rm_denied.json()["error"]["code"] == "GROUPING_LOCKED"

    # Teacher can still remove member and archive group even after GROUPING_LOCKED.
    t_rm = t_client.post(
        f"{GROUPS_API}{group.pk}{REMOVE_MEMBER_SUFFIX}",
        {"version": group.source_version, "user_id": str(member.pk), "reason": "Giảng viên xử lý"},
        format="json",
        **_idem(),
    )
    assert t_rm.status_code == 200
    t_arch = t_client.patch(
        f"{GROUPS_API}{group.pk}/",
        {
            "version": t_rm.json()["data"]["source_version"],
            "status": "ARCHIVED",
            "reason": "Giảng viên đóng nhóm",
        },
        format="json",
        **_idem(),
    )
    assert t_arch.status_code == 200


def test_class_teacher_primary_integrity_exit_active_guard_and_multirole_summary(make_user):
    primary = make_user(roles=("TEACHER",))
    co_teacher = make_user(roles=("TEACHER",))
    student = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    admin_teacher = make_user(roles=("TEACHER", "SYSTEM_ADMIN"))

    today = timezone.localdate()
    course = Course.objects.create(
        created_by_id=primary.pk, code=f"CT{uuid4().hex[:5].upper()}", name="CNPM"
    )
    sec1 = ClassSection.objects.create(
        course=course,
        code=f"S1{uuid4().hex[:5].upper()}",
        name="Lớp 1",
        term="2026-1",
        starts_on=today,
        ends_on=today + timedelta(days=60),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    sec2 = ClassSection.objects.create(
        course=course,
        code=f"S2{uuid4().hex[:5].upper()}",
        name="Lớp 2",
        term="2026-1",
        starts_on=today,
        ends_on=today + timedelta(days=60),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    ClassTeacher.objects.create(
        class_section=sec1, user_id=primary.pk, role="PRIMARY", status="ACTIVE"
    )
    ClassTeacher.objects.create(
        class_section=sec1, user_id=co_teacher.pk, role=CO_TEACHER_ROLE, status="ACTIVE"
    )
    ClassTeacher.objects.create(
        class_section=sec2, user_id=admin_teacher.pk, role="PRIMARY", status="ACTIVE"
    )
    left_enr = Enrollment.objects.create(
        class_section=sec1, user_id=student.pk, status="LEFT", left_at=timezone.now()
    )

    p_client = _client_for(primary)
    co_client = _client_for(co_teacher)

    # CO_TEACHER cannot remove PRIMARY or promote self to PRIMARY.
    assign_url = f"{CLASSES_API}{sec1.pk}/teachers/assign/"
    co_rm_primary = co_client.post(
        assign_url,
        {"version": sec1.version, "user_id": str(primary.pk), "role": "PRIMARY", "status": "LEFT"},
        format="json",
        **_idem(),
    )
    assert co_rm_primary.status_code == 403

    co_promote = co_client.post(
        assign_url,
        {
            "version": sec1.version,
            "user_id": str(co_teacher.pk),
            "role": "PRIMARY",
            "status": "ACTIVE",
        },
        format="json",
        **_idem(),
    )
    assert co_promote.status_code == 403

    # Cannot create synthetic ClassTeacher(LEFT) for student UUID.
    ghost_left = p_client.post(
        assign_url,
        {
            "version": sec1.version,
            "user_id": str(student.pk),
            "role": CO_TEACHER_ROLE,
            "status": "LEFT",
        },
        format="json",
        **_idem(),
    )
    assert ghost_left.status_code == 404
    assert not ClassTeacher.objects.filter(class_section=sec1, user_id=student.pk).exists()

    # Cannot remove or demote sole remaining PRIMARY teacher.
    sole_primary = p_client.post(
        assign_url,
        {
            "version": sec1.version,
            "user_id": str(primary.pk),
            "role": CO_TEACHER_ROLE,
            "status": "ACTIVE",
        },
        format="json",
        **_idem(),
    )
    assert sole_primary.status_code == 409
    assert sole_primary.json()["error"]["code"] == "PRIMARY_TEACHER_REQUIRED"

    # exit_class refuses to overwrite already LEFT enrollment.
    exit_left = p_client.post(
        f"{CLASSES_API}{sec1.pk}/enrollments/{left_enr.pk}/exit/",
        {"reason": "Ghi đè lịch sử"},
        format="json",
        **_idem(),
    )
    assert exit_left.status_code == 409
    left_enr.refresh_from_db()
    assert left_enr.status == "LEFT"

    # Multi-role TEACHER + SYSTEM_ADMIN sees all classes in summary (SYSTEM_ADMIN checked first).
    summary = _client_for(admin_teacher).get("/api/classroom/teacher/classes/summary/")
    assert summary.status_code == 200
    returned_ids = {item["class_id"] for item in summary.json()["data"]}
    assert {str(sec1.pk), str(sec2.pk)} <= returned_ids


_DISPLAY_NAME_KEY = "display_name"
_STUDENT_ID_KEY = "student_id"
_USER_ID_KEY = "user_id"
_MINIMAL_PROFILE_KEYS = {_USER_ID_KEY, _DISPLAY_NAME_KEY, _STUDENT_ID_KEY, "avatar_url"}
_JOIN_CODE_URL = "/api/classroom/groups/join/"
_CLASS_JOIN_URL = "/api/classroom/classes/join/"
_ACTIVITIES_SUFFIX = "/activities/"
_ENROLLMENTS_SUFFIX = "/enrollments/"
_JOIN_CODE_THROTTLE_SCOPE = "classroom_join_code"
_JOIN_REQUEST_SUBJECT = "GroupJoinRequest"
_SUBJECT_TYPE_KEY = "subject_type"


def _setup_two_classes_with_group(make_user):
    teacher = make_user(roles=("TEACHER",))
    leader = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    member = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    requester = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")
    outsider = make_user(roles=("STUDENT",), student_id=f"SV{uuid4().hex[:6].upper()}")

    today = timezone.localdate()
    course = Course.objects.create(
        created_by_id=teacher.pk, code=f"CR{uuid4().hex[:5].upper()}", name="SE"
    )
    sec1 = ClassSection.objects.create(
        course=course,
        code=f"S1{uuid4().hex[:5].upper()}",
        name="Lớp 1",
        term="2026-1",
        starts_on=today - timedelta(days=5),
        ends_on=today + timedelta(days=60),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    sec2 = ClassSection.objects.create(
        course=course,
        code=f"S2{uuid4().hex[:5].upper()}",
        name="Lớp 2",
        term="2026-1",
        starts_on=today - timedelta(days=5),
        ends_on=today + timedelta(days=60),
        status="OPEN",
        grouping_phase="FORMING",
        group_min_size=1,
        group_max_size=5,
    )
    ClassTeacher.objects.create(
        class_section=sec1, user_id=teacher.pk, role="PRIMARY", status="ACTIVE"
    )
    ClassTeacher.objects.create(
        class_section=sec2, user_id=teacher.pk, role="PRIMARY", status="ACTIVE"
    )
    group = StudyGroup.objects.create(
        class_section=sec1,
        name="Nhóm 1",
        status="ACTIVE",
        source_version=1,
        is_recruiting=True,
    )
    enr_leader = Enrollment.objects.create(
        class_section=sec1, user_id=leader.pk, status="ACTIVE", source="TEACHER"
    )
    enr_member = Enrollment.objects.create(
        class_section=sec1, user_id=member.pk, status="ACTIVE", source="TEACHER"
    )
    Enrollment.objects.create(
        class_section=sec1, user_id=requester.pk, status="ACTIVE", source="TEACHER"
    )
    Enrollment.objects.create(
        class_section=sec2, user_id=outsider.pk, status="ACTIVE", source="TEACHER"
    )
    GroupMember.objects.create(
        class_section=sec1, group=group, enrollment=enr_leader, role="LEADER", status="ACTIVE"
    )
    GroupMember.objects.create(
        class_section=sec1, group=group, enrollment=enr_member, role="MEMBER", status="ACTIVE"
    )
    return teacher, leader, member, requester, outsider, sec1, sec2, group, enr_member


def test_revoked_student_role_blocked_across_reads_and_reactivate_and_link_project(make_user):
    teacher, leader, member, _req, _out, sec1, _sec2, group, _enr = _setup_two_classes_with_group(
        make_user
    )

    stale_proj_id = uuid4()
    with pytest.raises(CoreAPIError) as stale_exc:
        link_project(
            stale_proj_id,
            sec1.pk,
            group.pk,
            actor_id=leader.pk,
            expected_source_version=group.source_version + 1,
        )
    assert stale_exc.value.code == "VERSION_CONFLICT"

    member_proj_id = uuid4()
    with pytest.raises(CoreAPIError) as role_exc:
        link_project(
            member_proj_id,
            sec1.pk,
            group.pk,
            actor_id=member.pk,
            expected_source_version=group.source_version,
        )
    assert role_exc.value.code == "LEADER_PERMISSION_REQUIRED"

    proj_id = uuid4()
    assert (
        link_project(
            proj_id,
            sec1.pk,
            group.pk,
            actor_id=leader.pk,
            expected_source_version=group.source_version,
        )
        is True
    )
    assert GroupProjectLink.objects.filter(project_id=proj_id, group=group).exists()

    m_client = _client_for(member)
    t_client = _client_for(teacher)

    assert m_client.get(f"{CLASSES_API}{sec1.pk}/").status_code == 200
    assert m_client.get(f"{GROUPS_API}{group.pk}/").status_code == 200

    # Revoking global STUDENT role removes visibility and blocks reactivation.
    UserGlobalRole.objects.filter(user=member, role__code="STUDENT").delete()
    assert m_client.get(f"{CLASSES_API}{sec1.pk}/").status_code == 404
    assert m_client.get(f"{GROUPS_API}{group.pk}/").status_code == 404
    listed = m_client.get(CLASSES_API)
    assert listed.status_code == 200
    assert all(c["id"] != str(sec1.pk) for c in listed.json()["data"])

    non_student_user = make_user(roles=("TEACHER",))
    left_enr = Enrollment.objects.create(
        class_section=sec1, user_id=non_student_user.pk, status="LEFT", left_at=timezone.now()
    )
    react_bad_role = t_client.post(
        f"{CLASSES_API}{sec1.pk}{_ENROLLMENTS_SUFFIX}{left_enr.pk}/reactivate/",
        {"reason": "Khôi phục lại"},
        format="json",
        **_idem(),
    )
    assert react_bad_role.status_code == 422
    assert react_bad_role.json()["error"]["code"] == "INVALID_STUDENT"

    disabled_student = make_user(roles=("STUDENT",), status=AccountStatus.SUSPENDED)
    disabled_enr = Enrollment.objects.create(
        class_section=sec1, user_id=disabled_student.pk, status="LEFT", left_at=timezone.now()
    )
    react_disabled = t_client.post(
        f"{CLASSES_API}{sec1.pk}{_ENROLLMENTS_SUFFIX}{disabled_enr.pk}/reactivate/",
        {"reason": "Khôi phục disabled"},
        format="json",
        **_idem(),
    )
    assert react_disabled.status_code == 422


def test_class_activities_student_profile_invite_invalidation_and_cross_class_join(
    make_user,
    monkeypatch,
):
    assert ClassJoinView.throttle_scope == _JOIN_CODE_THROTTLE_SCOPE
    assert GroupJoinView.throttle_scope == _JOIN_CODE_THROTTLE_SCOPE

    teacher, leader, member, requester, outsider, sec1, _sec2, group, _enr = (
        _setup_two_classes_with_group(make_user)
    )
    leader.profile.display_name = "Trưởng Nhóm Test"
    leader.profile.save(update_fields=(_DISPLAY_NAME_KEY,))
    member.profile.display_name = "Thành Viên Test"
    member.profile.save(update_fields=(_DISPLAY_NAME_KEY,))
    expected_profiles = {
        str(leader.pk): ("Trưởng Nhóm Test", leader.student_id),
        str(member.pk): ("Thành Viên Test", member.student_id),
    }
    t_client = _client_for(teacher)
    l_client = _client_for(leader)
    m_client = _client_for(member)
    r_client = _client_for(requester)
    o_client = _client_for(outsider)

    # M-2: Regular MEMBER does not see GroupJoinRequest activities in group_activities.
    join_req = r_client.post(
        f"{GROUPS_API}{group.pk}/join-requests/",
        {"message": "Cho mình vào nhóm"},
        format="json",
        **_idem(),
    )
    assert join_req.status_code == 201
    t_acts_resp = t_client.get(f"{GROUPS_API}{group.pk}{_ACTIVITIES_SUFFIX}")
    l_acts_resp = l_client.get(f"{GROUPS_API}{group.pk}{_ACTIVITIES_SUFFIX}")
    m_acts_resp = m_client.get(f"{GROUPS_API}{group.pk}{_ACTIVITIES_SUFFIX}")
    assert t_acts_resp.status_code == 200
    assert l_acts_resp.status_code == 200
    assert m_acts_resp.status_code == 200
    assert any(
        row[_SUBJECT_TYPE_KEY] == _JOIN_REQUEST_SUBJECT for row in t_acts_resp.json()["data"]
    )
    assert any(
        row[_SUBJECT_TYPE_KEY] == _JOIN_REQUEST_SUBJECT for row in l_acts_resp.json()["data"]
    )
    assert not any(
        row[_SUBJECT_TYPE_KEY] == _JOIN_REQUEST_SUBJECT for row in m_acts_resp.json()["data"]
    )
    assert l_client.get(f"{CLASSES_API}{sec1.pk}{_ACTIVITIES_SUFFIX}").status_code == 403
    assert m_client.get(f"{CLASSES_API}{sec1.pk}{_ACTIVITIES_SUFFIX}").status_code == 403

    # M-3 / Q3-A: Student gets minimal profile and ACTIVE-only members on group endpoints.
    # Issue group invite code first so M-4 removal invalidation is also verified.
    code_resp = l_client.post(
        f"{GROUPS_API}{group.pk}/invite-code/",
        {"version": group.source_version, "enabled": True},
        format="json",
        **_idem(),
    )
    assert code_resp.status_code == 200
    invite_code = code_resp.json()["data"]["code"]
    group.refresh_from_db()
    assert group.invite_code_hash

    # Cross-class student gets 404 RESOURCE_NOT_FOUND (no 403 oracle).
    cross_join = o_client.post(_JOIN_CODE_URL, {"code": invite_code}, format="json", **_idem())
    assert cross_join.status_code == 404
    assert cross_join.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

    def _assert_minimal_profile(profile_payload):
        assert set(profile_payload) == _MINIMAL_PROFILE_KEYS
        exp_name, exp_sid = expected_profiles[profile_payload[_USER_ID_KEY]]
        assert profile_payload[_DISPLAY_NAME_KEY] == exp_name
        assert profile_payload[_STUDENT_ID_KEY] == exp_sid

    my_grp = m_client.get(f"{CLASSES_API}{sec1.pk}/my-group/")
    assert my_grp.status_code == 200
    for row in my_grp.json()["data"]["members"]:
        _assert_minimal_profile(row["profile"])

    self_patch = m_client.patch(
        f"{GROUPS_API}{group.pk}/members/me/",
        {"responsibility": "Backend"},
        format="json",
    )
    assert self_patch.status_code == 200
    _assert_minimal_profile(self_patch.json()["data"]["profile"])

    resp_patch = l_client.patch(
        f"{GROUPS_API}{group.pk}/members/{member.pk}/",
        {"responsibility": "API"},
        format="json",
    )
    assert resp_patch.status_code == 200
    _assert_minimal_profile(resp_patch.json()["data"]["profile"])

    # Removing member invalidates invite code (M-4).
    rm_resp = t_client.post(
        f"{GROUPS_API}{group.pk}{REMOVE_MEMBER_SUFFIX}",
        {"version": group.source_version, "user_id": str(member.pk), "reason": "Chuyển nhóm"},
        format="json",
        **_idem(),
    )
    assert rm_resp.status_code == 200
    group.refresh_from_db()
    assert group.invite_code_hash is None
    assert group.invite_expires_at is None
    assert (
        r_client.post(_JOIN_CODE_URL, {"code": invite_code}, format="json", **_idem()).status_code
        == 404
    )

    # M-3 / Q3-A: Student ?status=REMOVED still only sees ACTIVE; Teacher sees full profile.
    student_members = l_client.get(f"{GROUPS_API}{group.pk}/members/?status=REMOVED")
    assert student_members.status_code == 200
    s_rows = student_members.json()["data"]
    assert all(row["status"] == "ACTIVE" for row in s_rows)
    for row in s_rows:
        _assert_minimal_profile(row["profile"])

    teacher_members = t_client.get(f"{GROUPS_API}{group.pk}/members/?status=REMOVED")
    assert teacher_members.status_code == 200
    t_rows = teacher_members.json()["data"]
    assert any(row["status"] == "REMOVED" for row in t_rows)
    assert any("email" in row["profile"] for row in t_rows)

    # M-9: join code throttle.
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, _JOIN_CODE_THROTTLE_SCOPE, "1/min")
    cache.clear()
    try:
        assert (
            r_client.post(
                _CLASS_JOIN_URL, {"code": "UNKNOWN"}, format="json", **_idem()
            ).status_code
            == 404
        )
        assert (
            r_client.post(
                _CLASS_JOIN_URL, {"code": "UNKNOWN"}, format="json", **_idem()
            ).status_code
            == 429
        )
    finally:
        cache.clear()
