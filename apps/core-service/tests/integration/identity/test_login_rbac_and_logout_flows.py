"""Integration tests for US2-01 login, role-based access control, and logout on PostgreSQL."""

from __future__ import annotations

from uuid import uuid4

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import AccountStatus, AuditLog, UserSession
from apps.courses.models import ClassSection, ClassTeacher, Course
from apps.groups.models import GroupProjectLink, StudyGroup
from apps.projects.models import Project

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _login_with_credentials(payload: dict) -> tuple[APIClient, dict]:
    client = APIClient()
    response = client.post("/api/auth/login", payload, format="json", secure=True)
    return client, response


@pytest.mark.case_id(
    "TC_US2_01_001",
    "TC_US2_01_002",
    "TC_US2_01_003",
    "TC_US2_01_004",
    "TC_US2_01_005",
    "TC_US2_01_006",
    "TC_US2_01_011",
    "TC_US2_01_012",
    "TC_US2_01_013",
)
def test_us2_02_login_rbac_session_revocation_and_audit(make_user):
    password = "StrongPassword123!"
    student = make_user(
        roles=("STUDENT",),
        username=f"sv_{uuid4().hex[:6]}",
        password=password,
        first_name="An",
        last_name="SinhVien",
    )
    teacher = make_user(
        roles=("TEACHER",),
        username=f"gv_{uuid4().hex[:6]}",
        password=password,
        first_name="Binh",
        last_name="GiangVien",
    )
    admin = make_user(
        roles=("SYSTEM_ADMIN",),
        username=f"ad_{uuid4().hex[:6]}",
        password=password,
        first_name="Cuong",
        last_name="QuanTri",
    )
    suspended = make_user(
        roles=("STUDENT",),
        password=password,
        status=AccountStatus.SUSPENDED,
    )
    pending = make_user(
        roles=("STUDENT",),
        password=password,
        verified=False,
    )

    # TC_US2_01_003: empty body, blank password, or both email + username -> 400 VALIDATION_ERROR
    anon = APIClient()
    for bad_body in [
        {},
        {"email": student.email, "password": ""},
        {"email": student.email, "username": student.username, "password": password},
    ]:
        bad_resp = anon.post("/api/auth/login", bad_body, format="json", secure=True)
        assert bad_resp.status_code == 400, bad_resp.content
        assert bad_resp.json()["error"]["code"] == "VALIDATION_ERROR"

    # TC_US2_01_002: wrong password -> 401; suspended -> 403 ACCOUNT_SUSPENDED; unverified -> 403
    _, wrong_pw = _login_with_credentials({"email": student.email, "password": "WrongPassword!"})
    assert wrong_pw.status_code == 401
    assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    _, susp_resp = _login_with_credentials({"email": suspended.email, "password": password})
    assert susp_resp.status_code == 403
    assert susp_resp.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

    with override_settings(ACCOUNT_EMAIL_VERIFICATION="mandatory"):
        _, pend_resp = _login_with_credentials({"email": pending.email, "password": password})
    assert pend_resp.status_code == 403
    assert pend_resp.json()["error"]["code"] == "ACCOUNT_PENDING_ACTIVATION"

    # TC_US2_01_001 & TC_US2_01_004: login with username/email and verify /api/auth/users/me roles
    sv_client_1, sv_login_1 = _login_with_credentials(
        {"username": student.username, "password": password, "device_name": "Desktop 1"}
    )
    assert sv_login_1.status_code == 200, sv_login_1.content
    sv_cookies_1 = sv_login_1.cookies
    sv_client_1.credentials(HTTP_AUTHORIZATION=f"Bearer {sv_login_1.json()['data']['access']}")

    sv_client_2, sv_login_2 = _login_with_credentials(
        {"email": student.email, "password": password, "device_name": "Mobile 2"}
    )
    assert sv_login_2.status_code == 200
    sv_client_2.credentials(HTTP_AUTHORIZATION=f"Bearer {sv_login_2.json()['data']['access']}")

    gv_client, gv_login = _login_with_credentials({"email": teacher.email, "password": password})
    assert gv_login.status_code == 200
    gv_client.credentials(HTTP_AUTHORIZATION=f"Bearer {gv_login.json()['data']['access']}")

    ad_client, ad_login = _login_with_credentials({"email": admin.email, "password": password})
    assert ad_login.status_code == 200
    ad_client.credentials(HTTP_AUTHORIZATION=f"Bearer {ad_login.json()['data']['access']}")

    for client_obj, expected_role in [
        (sv_client_1, "STUDENT"),
        (gv_client, "TEACHER"),
        (ad_client, "SYSTEM_ADMIN"),
    ]:
        me_resp = client_obj.get("/api/auth/users/me", secure=True)
        assert me_resp.status_code == 200
        assert expected_role in me_resp.json()["data"]["roles"]

    # TC_US2_01_005: RBAC matrix + cross-domain Work isolation for SYSTEM_ADMIN
    assert anon.get("/api/auth/users/me", secure=True).status_code == 401

    assert sv_client_1.get("/api/auth/admin/users", secure=True).status_code == 403
    assert gv_client.get("/api/auth/admin/users", secure=True).status_code == 403
    assert ad_client.get("/api/auth/admin/users", secure=True).status_code == 200

    assert sv_client_1.get("/api/auth/users/search", {"q": "gv_"}, secure=True).status_code == 403
    assert gv_client.get("/api/auth/users/search", {"q": "sv_"}, secure=True).status_code == 200

    course = Course.objects.create(
        created_by_id=teacher.pk, code=f"C{uuid4().hex[:5].upper()}", name="Test Course"
    )
    section = ClassSection.objects.create(
        course=course,
        code=f"CL{uuid4().hex[:5].upper()}",
        name="Class 1",
        term="2026-2",
        starts_on="2026-09-01",
        ends_on="2026-12-31",
    )
    ClassTeacher.objects.create(class_section=section, user_id=teacher.pk, role="PRIMARY")
    group = StudyGroup.objects.create(class_section=section, name="Group 1")
    project = Project.objects.create(
        identifier=f"P{uuid4().hex[:5].upper()}",
        name="Isolated Project",
        classroom_group_id=str(group.pk),
        class_id=str(section.pk),
    )
    GroupProjectLink.objects.create(class_section=section, group=group, project_id=project.pk)
    assert ad_client.get(f"/api/work/projects/{project.pk}/tasks/", secure=True).status_code == 404

    # TC_US2_01_006, 012, 013: logout device 1, keep device 2 active, then logout-all
    sv_client_1.cookies["refresh_token"] = sv_cookies_1["refresh_token"].value
    sv_client_1.cookies["csrftoken"] = sv_cookies_1["csrftoken"].value
    logout_resp = sv_client_1.post(
        "/api/auth/logout",
        {},
        format="json",
        HTTP_X_CSRFTOKEN=sv_cookies_1["csrftoken"].value,
        secure=True,
    )
    assert logout_resp.status_code == 200

    # Revoked token is rejected on both Identity and Classroom endpoints with 401 TOKEN_REVOKED
    me_revoked = sv_client_1.get("/api/auth/users/me", secure=True)
    assert me_revoked.status_code == 401
    assert me_revoked.json()["error"]["code"] == "TOKEN_REVOKED"

    cls_revoked = sv_client_1.get("/api/classroom/classes/", secure=True)
    assert cls_revoked.status_code == 401
    assert cls_revoked.json()["error"]["code"] == "TOKEN_REVOKED"

    # Second session remains active until logout-all
    assert sv_client_2.get("/api/auth/users/me", secure=True).status_code == 200
    assert (
        AuditLog.objects.filter(target_user_id=str(student.pk), action="LOGIN_SUCCESS").count() == 2
    )
    assert AuditLog.objects.filter(target_user_id=str(student.pk), action="LOGOUT").count() == 1
    assert (
        UserSession.objects.filter(user=student, is_revoked=True, revoked_reason="LOGOUT").count()
        == 1
    )

    logout_all_resp = sv_client_2.post("/api/auth/logout-all", {}, format="json", secure=True)
    assert logout_all_resp.status_code == 200
    assert logout_all_resp.json()["data"]["revoked_sessions_count"] == 1
    assert sv_client_2.get("/api/auth/users/me", secure=True).status_code == 401
