"""Integration tests for US2-02 class creation/join code and US2-03 joining class by code."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User, UserSession
from apps.activities.models import ClassroomActivity
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.courses.access_codes import code_hash
from apps.courses.models import ClassSection, Course, Enrollment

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
        user_agent="pytest-classroom-us2",
        expires_at=token_expiry(refresh),
    )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


@pytest.mark.case_id(
    "TC_US2_02_001",
    "TC_US2_02_002",
    "TC_US2_02_003",
    "TC_US2_02_004",
    "TC_US2_02_005",
    "TC_US2_02_006",
    "TC_US2_02_007",
    "TC_US2_02_013",
    "TC_US2_02_014",
)
def test_us2_03_teacher_creates_class_issues_join_code_and_isolation(make_user):
    admin = make_user(roles=("SYSTEM_ADMIN",), first_name="Quan", last_name="Tri")
    teacher_1 = make_user(roles=("TEACHER",), first_name="Lan", last_name="Pham")
    teacher_2 = make_user(roles=("TEACHER",), first_name="Minh", last_name="Tran")
    student = make_user(
        roles=("STUDENT",),
        first_name="An",
        last_name="Le",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )

    anon = APIClient()
    admin_client = _session_client(admin)
    t1_client = _session_client(teacher_1)
    t2_client = _session_client(teacher_2)
    s_client = _session_client(student)

    course = Course.objects.create(
        created_by_id=teacher_1.pk,
        code=f"CS{uuid4().hex[:5].upper()}",
        name="Kiểm thử phần mềm",
    )
    archived_course = Course.objects.create(
        created_by_id=teacher_1.pk,
        code=f"ARC{uuid4().hex[:5].upper()}",
        name="Môn học lưu trữ",
        archived_at=datetime.now(UTC) - timedelta(days=1),
    )

    today = datetime.now(UTC).date()
    valid_payload = {
        "course_id": str(course.pk),
        "code": f" cl{uuid4().hex[:5].lower()} ",
        "name": "Lớp Kiểm thử 01",
        "term": "2026-2",
        "starts_on": today.isoformat(),
        "ends_on": (today + timedelta(days=90)).isoformat(),
        "group_min_size": 1,
        "group_max_size": 5,
    }

    # TC_US2_02_001: unauthenticated -> 401
    assert (
        anon.post("/api/classroom/classes/", valid_payload, format="json", **_idem()).status_code
        == 401
    )

    # TC_US2_02_006: student cannot create class -> 403
    assert (
        s_client.post(
            "/api/classroom/classes/", valid_payload, format="json", **_idem()
        ).status_code
        == 403
    )

    # TC_US2_02_003: validation errors (missing fields/dates/sizes/key, archived course)
    assert (
        t1_client.post("/api/classroom/classes/", {}, format="json", **_idem()).status_code == 400
    )
    assert (
        t1_client.post(
            "/api/classroom/classes/",
            {
                **valid_payload,
                "starts_on": (today + timedelta(days=5)).isoformat(),
                "ends_on": today.isoformat(),
            },
            format="json",
            **_idem(),
        ).status_code
        == 400
    )
    assert (
        t1_client.post(
            "/api/classroom/classes/",
            {**valid_payload, "group_min_size": 5, "group_max_size": 2},
            format="json",
            **_idem(),
        ).status_code
        == 400
    )
    assert (
        t1_client.post("/api/classroom/classes/", valid_payload, format="json").status_code == 400
    )
    assert (
        t1_client.post(
            "/api/classroom/classes/",
            {**valid_payload, "course_id": str(archived_course.pk)},
            format="json",
            **_idem(),
        ).status_code
        == 404
    )

    # TC_US2_02_006C: teacher cannot assign another teacher as PRIMARY -> 403
    assert (
        t1_client.post(
            "/api/classroom/classes/",
            {**valid_payload, "primary_teacher_id": str(teacher_2.pk)},
            format="json",
            **_idem(),
        ).status_code
        == 403
    )

    # TC_US2_02_002, 004, 014: create class, replay, duplicate code, list, no hash leak
    create_key = _idem()
    created_resp = t1_client.post(
        "/api/classroom/classes/", valid_payload, format="json", **create_key
    )
    assert created_resp.status_code == 201, created_resp.content
    cls_data = created_resp.json()["data"]
    assert cls_data["code"] == valid_payload["code"].strip().upper()
    assert "join_code_hash" not in cls_data

    replay_resp = t1_client.post(
        "/api/classroom/classes/", valid_payload, format="json", **create_key
    )
    assert replay_resp.status_code == 201
    assert replay_resp.json()["data"]["id"] == cls_data["id"]

    dup_code_resp = t1_client.post(
        "/api/classroom/classes/", valid_payload, format="json", **_idem()
    )
    assert dup_code_resp.status_code == 409
    assert dup_code_resp.json()["error"]["code"] == "CLASS_CODE_EXISTS"

    listed_resp = t1_client.get("/api/classroom/classes/", {"search": cls_data["code"]})
    assert listed_resp.status_code == 200
    assert [row["id"] for row in listed_resp.json()["data"]] == [cls_data["id"]]

    # TC_US2_02_007 & 006B: teacher_1 PRIMARY; teacher_2 404; enrolled student gets 403 on code
    teachers_resp = t1_client.get(f"/api/classroom/classes/{cls_data['id']}/teachers/")
    assert teachers_resp.status_code == 200
    assert teachers_resp.json()["data"][0]["user_id"] == str(teacher_1.pk)
    assert teachers_resp.json()["data"][0]["role"] == "PRIMARY"
    assert t2_client.get(f"/api/classroom/classes/{cls_data['id']}/").status_code == 404
    Enrollment.objects.create(class_section_id=cls_data["id"], user_id=student.pk)
    assert (
        s_client.post(
            f"/api/classroom/classes/{cls_data['id']}/join-code/",
            {"version": cls_data["version"], "enabled": True},
            format="json",
            **_idem(),
        ).status_code
        == 403
    )

    # TC_US2_02_005: issue join code (past expiry -> 400; valid -> 200; stale version -> 409)
    past_exp = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert (
        t1_client.post(
            f"/api/classroom/classes/{cls_data['id']}/join-code/",
            {"version": cls_data["version"], "enabled": True, "expires_at": past_exp},
            format="json",
            **_idem(),
        ).status_code
        == 400
    )
    code_resp = t1_client.post(
        f"/api/classroom/classes/{cls_data['id']}/join-code/",
        {"version": cls_data["version"], "enabled": True},
        format="json",
        **_idem(),
    )
    assert code_resp.status_code == 200
    code_data = code_resp.json()["data"]
    assert len(code_data["code"]) >= 6
    assert code_data["version"] == cls_data["version"] + 1

    stale_resp = t1_client.post(
        f"/api/classroom/classes/{cls_data['id']}/join-code/",
        {"version": cls_data["version"], "enabled": True},
        format="json",
        **_idem(),
    )
    assert stale_resp.status_code == 409
    assert stale_resp.json()["error"]["code"] == "VERSION_CONFLICT"

    # TC_US2_02_013: SYSTEM_ADMIN assigns valid teacher (201) vs student (422 INVALID_TEACHER)
    bad_admin_cls = admin_client.post(
        "/api/classroom/classes/",
        {
            **valid_payload,
            "code": f"ADM{uuid4().hex[:5].upper()}",
            "primary_teacher_id": str(student.pk),
        },
        format="json",
        **_idem(),
    )
    assert bad_admin_cls.status_code == 422
    assert bad_admin_cls.json()["error"]["code"] == "INVALID_TEACHER"

    ok_admin_cls = admin_client.post(
        "/api/classroom/classes/",
        {
            **valid_payload,
            "code": f"ADM{uuid4().hex[:5].upper()}",
            "primary_teacher_id": str(teacher_2.pk),
        },
        format="json",
        **_idem(),
    )
    assert ok_admin_cls.status_code == 201
    assert ok_admin_cls.json()["data"]["primary_teacher_id"] == str(teacher_2.pk)

    # TC_US2_02_014: ClassroomActivity audit records exist
    assert ClassroomActivity.objects.filter(
        class_section_id=cls_data["id"], verb="class.created"
    ).exists()
    assert ClassroomActivity.objects.filter(
        class_section_id=cls_data["id"], verb="class.code.changed"
    ).exists()


@pytest.mark.case_id(
    "TC_US2_03_001",
    "TC_US2_03_002",
    "TC_US2_03_003",
    "TC_US2_03_004",
    "TC_US2_03_005",
    "TC_US2_03_006",
    "TC_US2_03_007",
    "TC_US2_03_011",
    "TC_US2_03_012",
    "TC_US2_03_013",
)
def test_us2_04_student_joins_class_by_code_guards_idempotency_and_isolation(make_user):
    teacher = make_user(roles=("TEACHER",), first_name="Giao", last_name="Vien")
    joiner = make_user(
        roles=("STUDENT",),
        first_name="Binh",
        last_name="Tran",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )
    removed_student = make_user(
        roles=("STUDENT",),
        first_name="Cuong",
        last_name="Ho",
        student_id=f"SV{uuid4().hex[:6].upper()}",
    )

    anon = APIClient()
    t_client = _session_client(teacher)
    s_client = _session_client(joiner)
    rem_client = _session_client(removed_student)

    course = Course.objects.create(
        created_by_id=teacher.pk,
        code=f"SE{uuid4().hex[:5].upper()}",
        name="Công nghệ phần mềm",
    )
    now = datetime.now(UTC)
    today = now.date()

    # Create main open class + issue code via API
    cls_resp = t_client.post(
        "/api/classroom/classes/",
        {
            "course_id": str(course.pk),
            "code": f"CLS{uuid4().hex[:5].upper()}",
            "name": "Lớp Chính US2-03",
            "term": "2026-2",
            "starts_on": today.isoformat(),
            "ends_on": (today + timedelta(days=90)).isoformat(),
        },
        format="json",
        **_idem(),
    )
    assert cls_resp.status_code == 201
    open_cls = cls_resp.json()["data"]
    code_resp = t_client.post(
        f"/api/classroom/classes/{open_cls['id']}/join-code/",
        {"version": open_cls["version"], "enabled": True},
        format="json",
        **_idem(),
    )
    assert code_resp.status_code == 200
    valid_code = code_resp.json()["data"]["code"]
    latest_version = code_resp.json()["data"]["version"]

    # Seed expired & closed sections + REMOVED enrollment
    expired_code = f"EXP{uuid4().hex[:6].upper()}"
    ClassSection.objects.create(
        course=course,
        code=f"EXP_{uuid4().hex[:5].upper()}",
        name="Lớp Hết Hạn",
        term="2026-2",
        starts_on=today,
        ends_on=today + timedelta(days=30),
        status="OPEN",
        join_code_hash=code_hash(expired_code),
        join_code_expires_at=now - timedelta(seconds=10),
    )
    closed_code = f"CLD{uuid4().hex[:6].upper()}"
    ClassSection.objects.create(
        course=course,
        code=f"CLD_{uuid4().hex[:5].upper()}",
        name="Lớp Đã Đóng",
        term="2026-2",
        starts_on=today,
        ends_on=today + timedelta(days=30),
        status="CLOSED",
        join_code_hash=code_hash(closed_code),
        join_code_expires_at=now + timedelta(days=7),
    )
    Enrollment.objects.create(
        class_section_id=open_cls["id"],
        user_id=removed_student.pk,
        status="REMOVED",
        left_at=now - timedelta(days=1),
    )

    # TC_US2_03_001 & 011: unauth 401, teacher 403, missing/non-UUID Idempotency-Key 400
    assert (
        anon.post(
            "/api/classroom/classes/join/", {"code": valid_code}, format="json", **_idem()
        ).status_code
        == 401
    )
    assert (
        t_client.post(
            "/api/classroom/classes/join/", {"code": valid_code}, format="json", **_idem()
        ).status_code
        == 403
    )
    assert (
        s_client.post(
            "/api/classroom/classes/join/", {"code": valid_code}, format="json"
        ).status_code
        == 400
    )
    assert (
        s_client.post(
            "/api/classroom/classes/join/",
            {"code": valid_code},
            format="json",
            **_idem("not-a-uuid"),
        ).status_code
        == 400
    )

    # TC_US2_03_007: before joining, student gets 404 on class detail, /groups/, /open-groups/
    for endpoint in (
        f"/api/classroom/classes/{open_cls['id']}/",
        f"/api/classroom/classes/{open_cls['id']}/groups/",
        f"/api/classroom/classes/{open_cls['id']}/open-groups/",
    ):
        assert s_client.get(endpoint).status_code == 404

    # TC_US2_03_004: empty (400), unknown (404), expired/closed/inactive enrollment (409)
    assert (
        s_client.post(
            "/api/classroom/classes/join/", {"code": ""}, format="json", **_idem()
        ).status_code
        == 400
    )
    assert (
        s_client.post(
            "/api/classroom/classes/join/", {"code": "UNKNOWN999"}, format="json", **_idem()
        ).status_code
        == 404
    )

    exp_resp = s_client.post(
        "/api/classroom/classes/join/", {"code": expired_code}, format="json", **_idem()
    )
    assert exp_resp.status_code == 409
    assert exp_resp.json()["error"]["code"] == "ACCESS_CODE_EXPIRED"

    cld_resp = s_client.post(
        "/api/classroom/classes/join/", {"code": closed_code}, format="json", **_idem()
    )
    assert cld_resp.status_code == 409
    assert cld_resp.json()["error"]["code"] == "CLASS_NOT_OPEN"

    rem_resp = rem_client.post(
        "/api/classroom/classes/join/", {"code": valid_code}, format="json", **_idem()
    )
    assert rem_resp.status_code == 409
    assert rem_resp.json()["error"]["code"] == "ENROLLMENT_INACTIVE"

    assert s_client.get("/api/classroom/classes/").json()["data"] == []

    # TC_US2_03_002, 003, 005, 006, 012: join, replay, rejoin
    join_key = _idem()
    joined = s_client.post(
        "/api/classroom/classes/join/", {"code": valid_code}, format="json", **join_key
    )
    assert joined.status_code == 201, joined.content
    assert joined.json()["data"]["status"] == "ACTIVE"

    replayed = s_client.post(
        "/api/classroom/classes/join/", {"code": valid_code}, format="json", **join_key
    )
    assert replayed.status_code == 201
    assert replayed.json()["data"]["id"] == joined.json()["data"]["id"]

    rejoined = s_client.post(
        "/api/classroom/classes/join/", {"code": valid_code}, format="json", **_idem()
    )
    assert rejoined.status_code == 200
    assert "đã tham gia lớp học" in rejoined.json()["message"].lower()

    assert (
        Enrollment.objects.filter(class_section_id=open_cls["id"], user_id=joiner.pk).count() == 1
    )
    assert (
        ClassroomActivity.objects.filter(
            subject_id=joined.json()["data"]["id"], verb="enrollment.joined"
        ).count()
        == 1
    )

    # TC_US2_03_003 & TC_US2_03_007: class appears in student's list and detail/groups are now 200
    student_classes = s_client.get("/api/classroom/classes/")
    assert student_classes.status_code == 200
    assert [row["id"] for row in student_classes.json()["data"]] == [open_cls["id"]]
    for endpoint in (
        f"/api/classroom/classes/{open_cls['id']}/",
        f"/api/classroom/classes/{open_cls['id']}/groups/",
        f"/api/classroom/classes/{open_cls['id']}/open-groups/",
    ):
        assert s_client.get(endpoint).status_code == 200

    # TC_US2_03_013: disabling join code immediately invalidates old code (404)
    disable_resp = t_client.post(
        f"/api/classroom/classes/{open_cls['id']}/join-code/",
        {"version": latest_version, "enabled": False},
        format="json",
        **_idem(),
    )
    assert disable_resp.status_code == 200
    assert (
        s_client.post(
            "/api/classroom/classes/join/", {"code": valid_code}, format="json", **_idem()
        ).status_code
        == 404
    )
