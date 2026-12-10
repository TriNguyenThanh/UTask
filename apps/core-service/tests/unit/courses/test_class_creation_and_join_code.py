"""Unit tests for US2-02 class creation serializers, join code issuance, and permissions."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from django.db import IntegrityError

from apps.courses import permissions
from apps.courses.serializers.classes import ClassInputSerializer, CodeInputSerializer
from apps.courses.services import classes as class_service
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


@pytest.mark.case_id("TC_US2_02_002", "TC_US2_02_003", "TC_US2_02_008")
def test_class_input_serializer_bva_and_validation():
    course_id = str(uuid4())
    base = {
        "course_id": course_id,
        "code": " cnpm_01 ",
        "name": "Kiểm thử phần mềm",
        "term": "2026-2",
        "starts_on": "2026-09-01",
        "ends_on": "2026-12-31",
    }
    valid_ser = ClassInputSerializer(data=base)
    assert valid_ser.is_valid(), valid_ser.errors
    assert valid_ser.validated_data["code"] == "CNPM_01"

    # Minimum boundaries (len=1, starts_on == ends_on, group_min_size == group_max_size == 1)
    min_ser = ClassInputSerializer(
        data={
            "course_id": course_id,
            "code": "A",
            "name": "B",
            "term": "1",
            "starts_on": "2026-09-01",
            "ends_on": "2026-09-01",
            "group_min_size": 1,
            "group_max_size": 1,
        }
    )
    assert min_ser.is_valid(), min_ser.errors

    # Maximum boundaries (code=50, name=200, term=100)
    max_ser = ClassInputSerializer(
        data={
            **base,
            "code": "C" * 50,
            "name": "N" * 200,
            "term": "T" * 100,
        }
    )
    assert max_ser.is_valid(), max_ser.errors

    # Invalid cases: missing required fields, over max length, inverted dates/sizes, extra field
    for bad in [
        {},
        {**base, "code": ""},
        {**base, "code": "C" * 51},
        {**base, "name": "N" * 201},
        {**base, "term": "T" * 101},
        {**base, "starts_on": "2026-12-31", "ends_on": "2026-09-01"},
        {**base, "group_min_size": 0, "group_max_size": 4},
        {**base, "group_min_size": 5, "group_max_size": 3},
        {**base, "unknown": True},
    ]:
        assert not ClassInputSerializer(data=bad).is_valid(), f"Expected invalid for {bad}"


@pytest.mark.case_id("TC_US2_02_005", "TC_US2_02_009")
def test_code_input_serializer_validates_version_and_enabled_bounds():
    ok_default = CodeInputSerializer(data={"version": 1})
    assert ok_default.is_valid(), ok_default.errors
    assert ok_default.validated_data["enabled"] is True

    ok_disable = CodeInputSerializer(data={"version": 2, "enabled": False})
    assert ok_disable.is_valid(), ok_disable.errors

    for bad in [{}, {"version": 0}, {"version": 1, "extra": 1}]:
        assert not CodeInputSerializer(data=bad).is_valid(), f"Expected invalid for {bad}"


@pytest.mark.case_id("TC_US2_02_006", "TC_US2_02_007", "TC_US2_02_010")
def test_create_class_and_verified_teacher_cover_permissions_and_replay():
    teacher_id = uuid4()
    other_teacher_id = uuid4()
    course = SimpleNamespace(pk=uuid4())
    request = SimpleNamespace(user=SimpleNamespace(id=teacher_id), headers={})
    payload = {
        "course_id": course.pk,
        "code": "SE101",
        "name": "Lớp SE101",
        "term": "2026-2",
        "starts_on": date(2026, 9, 1),
        "ends_on": date(2026, 12, 31),
        "group_min_size": 1,
        "group_max_size": 5,
    }

    # Student blocked by require_role -> 403
    with (
        patch(
            "apps.courses.services.classes.require_role",
            side_effect=CoreAPIError("PERMISSION_DENIED", "Không có quyền", 403),
        ),
        pytest.raises(CoreAPIError) as role_exc,
    ):
        class_service.create_class(request, payload)
    assert role_exc.value.status_code == 403

    # Replay path returns cached receipt after lock + require_manage
    saved_receipt = SimpleNamespace(status="COMPLETED", scope_id=uuid4())
    with (
        patch("apps.courses.services.classes.require_role"),
        patch("apps.courses.services.classes.require_key", return_value=str(uuid4())),
        patch("apps.courses.services.classes.receipt_scope", return_value={"s": "1"}),
        patch("apps.courses.services.classes.lookup_receipt", return_value=saved_receipt),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.lock_class", return_value=SimpleNamespace(pk=uuid4())),
        patch("apps.courses.services.classes.require_manage"),
        patch(
            "apps.courses.services.classes.replay_response", return_value="replayed-201"
        ) as mock_rep,
    ):
        assert class_service.create_class(request, payload) == "replayed-201"
    mock_rep.assert_called_once_with(saved_receipt)

    # Non-admin teacher cannot assign another primary_teacher_id -> 403
    with (
        patch("apps.courses.services.classes.require_role"),
        patch("apps.courses.services.classes.require_key", return_value=str(uuid4())),
        patch("apps.courses.services.classes.receipt_scope", return_value={"s": "1"}),
        patch("apps.courses.services.classes.lookup_receipt", return_value=None),
        patch("apps.courses.services.classes.actor_roles", return_value={"TEACHER"}),
        pytest.raises(CoreAPIError) as assign_exc,
    ):
        class_service.create_class(request, {**payload, "primary_teacher_id": other_teacher_id})
    assert assign_exc.value.status_code == 403
    assert assign_exc.value.code == "PERMISSION_DENIED"

    # verified_teacher rejects non-teacher / inactive users -> 422 INVALID_TEACHER
    with (
        patch("apps.courses.services.classes.get_users_batch", return_value=[]),
        patch(
            "apps.courses.services.classes.normalize_users_batch",
            return_value={
                str(other_teacher_id): {
                    "id": str(other_teacher_id),
                    "roles": ["STUDENT"],
                    "account_status": "ACTIVE",
                }
            },
        ),
        pytest.raises(CoreAPIError) as invalid_t_exc,
    ):
        class_service.verified_teacher(other_teacher_id)
    assert invalid_t_exc.value.status_code == 422
    assert invalid_t_exc.value.code == "INVALID_TEACHER"

    # Happy path creates ClassSection + PRIMARY ClassTeacher + activity
    section = SimpleNamespace(pk=uuid4())
    fresh_receipt = SimpleNamespace(status="IN_PROGRESS", scope_id=None)
    with (
        patch("apps.courses.services.classes.require_role"),
        patch("apps.courses.services.classes.require_key", return_value=str(uuid4())),
        patch("apps.courses.services.classes.receipt_scope", return_value={"s": "1"}),
        patch("apps.courses.services.classes.lookup_receipt", return_value=None),
        patch("apps.courses.services.classes.actor_roles", return_value={"TEACHER"}),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.begin_receipt", return_value=fresh_receipt),
        patch("apps.courses.services.classes.Course.objects"),
        patch("apps.courses.services.classes.get_object_or_404", return_value=course),
        patch(
            "apps.courses.services.classes.ClassSection.objects.create", return_value=section
        ) as mock_sec_create,
        patch("apps.courses.services.classes.ClassTeacher.objects.create") as mock_ct_create,
        patch("apps.courses.services.classes.ClassSerializer") as mock_ser,
        patch("apps.courses.services.classes.record_activity") as mock_act,
        patch(
            "apps.courses.services.classes.finish_receipt", return_value="created-201"
        ) as mock_fin,
    ):
        mock_ser.return_value.data = {"id": str(section.pk)}
        res = class_service.create_class(request, payload)
    assert res == "created-201"
    mock_sec_create.assert_called_once()
    mock_ct_create.assert_called_once_with(
        class_section=section, user_id=teacher_id, role="PRIMARY"
    )
    mock_act.assert_called_once()
    mock_fin.assert_called_once_with(
        fresh_receipt,
        {"id": str(section.pk)},
        status=201,
        message="Đã tạo lớp học và phân công giảng viên chính.",
    )


@pytest.mark.case_id("TC_US2_02_005", "TC_US2_02_009", "TC_US2_02_011")
def test_issue_class_code_covers_expiry_disable_collision_and_success_branches():
    actor = SimpleNamespace(id=uuid4())
    request = SimpleNamespace(user=actor)
    class_id = uuid4()

    def _section(version=1):
        return SimpleNamespace(
            pk=class_id,
            version=version,
            join_code_hash=None,
            join_code_expires_at=None,
            save=MagicMock(),
        )

    # Past expires_at rejected -> 400 VALIDATION_ERROR
    past = datetime.now(UTC) - timedelta(minutes=5)
    with (
        patch("apps.courses.services.classes.actor_roles"),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.lock_class", return_value=_section(1)),
        patch("apps.courses.services.classes.require_read"),
        patch("apps.courses.services.classes.require_manage"),
        patch(
            "apps.courses.services.classes.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.courses.services.classes.require_open"),
        pytest.raises(CoreAPIError) as exp_exc,
    ):
        class_service.issue_class_code(
            request, class_id, {"version": 1, "enabled": True, "expires_at": past}
        )
    assert exp_exc.value.status_code == 400
    assert exp_exc.value.code == "VALIDATION_ERROR"

    # Stale version -> 409 VERSION_CONFLICT
    with (
        patch("apps.courses.services.classes.actor_roles"),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.lock_class", return_value=_section(3)),
        patch("apps.courses.services.classes.require_read"),
        patch("apps.courses.services.classes.require_manage"),
        patch(
            "apps.courses.services.classes.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.courses.services.classes.require_open"),
        pytest.raises(CoreAPIError) as ver_exc,
    ):
        class_service.issue_class_code(request, class_id, {"version": 2, "enabled": True})
    assert ver_exc.value.status_code == 409
    assert ver_exc.value.code == "VERSION_CONFLICT"

    # Hash collision exhausted -> 503 ACCESS_CODE_UNAVAILABLE
    class _PgCause(Exception):
        def __init__(self, constraint_name: str):
            super().__init__(constraint_name)
            self.diag = SimpleNamespace(constraint_name=constraint_name)

    collision_err = IntegrityError("dup")
    collision_err.__cause__ = _PgCause("uq_class_sections_join_code")
    sec_col = _section(1)
    sec_col.save.side_effect = collision_err
    with (
        patch("apps.courses.services.classes.actor_roles"),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.lock_class", return_value=sec_col),
        patch("apps.courses.services.classes.require_read"),
        patch("apps.courses.services.classes.require_manage"),
        patch(
            "apps.courses.services.classes.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.courses.services.classes.require_open"),
        patch("apps.courses.services.classes.generate_code", return_value="ABCDEF123456"),
        patch("apps.courses.services.classes.code_hash", return_value="hash-1"),
        pytest.raises(CoreAPIError) as col_exc,
    ):
        class_service.issue_class_code(request, class_id, {"version": 1, "enabled": True})
    assert col_exc.value.status_code == 503
    assert col_exc.value.code == "ACCESS_CODE_UNAVAILABLE"

    # Non-join-code IntegrityError is re-raised
    other_err = IntegrityError("other")
    other_err.__cause__ = _PgCause("other_constraint")
    sec_other_err = _section(1)
    sec_other_err.save.side_effect = other_err
    with (
        patch("apps.courses.services.classes.actor_roles"),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.lock_class", return_value=sec_other_err),
        patch("apps.courses.services.classes.require_read"),
        patch("apps.courses.services.classes.require_manage"),
        patch(
            "apps.courses.services.classes.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.courses.services.classes.require_open"),
        patch("apps.courses.services.classes.generate_code", return_value="ABCDEF123456"),
        patch("apps.courses.services.classes.code_hash", return_value="hash-1"),
        pytest.raises(IntegrityError),
    ):
        class_service.issue_class_code(request, class_id, {"version": 1, "enabled": True})

    # Disabling code (enabled=False) clears hash/expiry without returning plaintext code
    sec_off = _section(1)
    with (
        patch("apps.courses.services.classes.actor_roles"),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.lock_class", return_value=sec_off),
        patch("apps.courses.services.classes.require_read"),
        patch("apps.courses.services.classes.require_manage"),
        patch(
            "apps.courses.services.classes.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.courses.services.classes.require_open"),
        patch("apps.courses.services.classes.record_activity"),
        patch(
            "apps.courses.services.classes.finish_receipt",
            side_effect=lambda _r, data, **_kw: SimpleNamespace(data={"data": data}),
        ),
    ):
        resp_off = class_service.issue_class_code(
            request, class_id, {"version": 1, "enabled": False}
        )
    assert sec_off.join_code_hash is None
    assert sec_off.join_code_expires_at is None
    assert sec_off.version == 2
    assert "code" not in resp_off.data["data"]

    # Happy path enabled=True generates plaintext code & bumps version
    sec_on = _section(2)
    with (
        patch("apps.courses.services.classes.actor_roles"),
        patch(
            "apps.courses.services.classes.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.courses.services.classes.lock_class", return_value=sec_on),
        patch("apps.courses.services.classes.require_read"),
        patch("apps.courses.services.classes.require_manage"),
        patch(
            "apps.courses.services.classes.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.courses.services.classes.require_open"),
        patch("apps.courses.services.classes.generate_code", return_value="JOIN2026ABCD"),
        patch("apps.courses.services.classes.code_hash", return_value="hash-join"),
        patch("apps.courses.services.classes.record_activity"),
        patch(
            "apps.courses.services.classes.finish_receipt",
            side_effect=lambda _r, data, **_kw: SimpleNamespace(data={"data": data}),
        ),
    ):
        resp_on = class_service.issue_class_code(request, class_id, {"version": 2, "enabled": True})
    assert sec_on.version == 3
    assert resp_on.data["data"]["code"] == "JOIN2026ABCD"


@pytest.mark.case_id("TC_US2_02_006", "TC_US2_02_007", "TC_US2_02_012")
def test_course_permissions_cover_class_read_manage_visibility_and_open_guards(monkeypatch):
    actor_id = uuid4()
    section = SimpleNamespace(pk=uuid4(), status="OPEN", grouping_phase="FORMING")

    # require_read -> 404 when neither teacher, enrolled student, nor admin
    req_outsider = SimpleNamespace(classroom_roles={"STUDENT"}, user=SimpleNamespace(id=actor_id))
    ct_mgr = MagicMock()
    ct_mgr.filter.return_value.exists.return_value = False
    enr_mgr = MagicMock()
    enr_mgr.filter.return_value.exists.return_value = False
    monkeypatch.setattr(permissions.ClassTeacher, "objects", ct_mgr)
    monkeypatch.setattr(permissions.Enrollment, "objects", enr_mgr)
    with pytest.raises(CoreAPIError) as read_exc:
        permissions.require_read(req_outsider, section)
    assert read_exc.value.status_code == 404
    assert read_exc.value.code == "RESOURCE_NOT_FOUND"

    # require_manage rejects non-assigned teacher -> 403
    req_other_teacher = SimpleNamespace(
        classroom_roles={"TEACHER"}, user=SimpleNamespace(id=actor_id)
    )
    with pytest.raises(CoreAPIError) as mgr_exc:
        permissions.require_manage(req_other_teacher, section)
    assert mgr_exc.value.status_code == 403
    assert mgr_exc.value.code == "PERMISSION_DENIED"

    # visible_classes scopes ADMIN to all, TEACHER to enrolled|teaching, STUDENT to enrolled
    cs_mgr = MagicMock()
    monkeypatch.setattr(permissions.ClassSection, "objects", cs_mgr)
    assert (
        permissions.visible_classes(
            SimpleNamespace(classroom_roles={"SYSTEM_ADMIN"}, user=SimpleNamespace(id=actor_id))
        )
        is cs_mgr.all.return_value
    )

    permissions.visible_classes(req_other_teacher)
    assert cs_mgr.all.return_value.filter.called

    # require_open enforces OPEN status and FORMING grouping phase
    with pytest.raises(CoreAPIError) as closed_exc:
        permissions.require_open(SimpleNamespace(status="CLOSED", grouping_phase="FORMING"))
    assert closed_exc.value.code == "CLASS_NOT_OPEN"

    with pytest.raises(CoreAPIError) as locked_exc:
        permissions.require_open(
            SimpleNamespace(status="OPEN", grouping_phase="LOCKED"), forming=True
        )
    assert locked_exc.value.code == "GROUPING_LOCKED"
