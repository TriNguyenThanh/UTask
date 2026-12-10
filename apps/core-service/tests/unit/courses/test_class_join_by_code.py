"""Unit tests for US2-03 joining a class section by join code."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.http import Http404

from apps.courses.serializers.enrollments import JoinCodeSerializer
from apps.courses.services import enrollments as enrollment_service
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


@pytest.mark.case_id("TC_US2_03_004", "TC_US2_03_008")
def test_join_code_serializer_enforces_class_code_boundaries():
    assert JoinCodeSerializer(data={"code": "A"}).is_valid()
    assert JoinCodeSerializer(data={"code": "K" * 100}).is_valid()
    for bad in [{}, {"code": ""}, {"code": "K" * 101}, {"code": "CLS001", "extra": 1}]:
        assert not JoinCodeSerializer(data=bad).is_valid(), f"Expected invalid for {bad}"


@pytest.mark.case_id(
    "TC_US2_03_001",
    "TC_US2_03_002",
    "TC_US2_03_004",
    "TC_US2_03_005",
    "TC_US2_03_006",
    "TC_US2_03_009",
    "TC_US2_03_010",
)
def test_join_class_service_covers_roles_expiry_inactive_idempotency_and_rejoin():
    user = SimpleNamespace(id=uuid4())
    request = SimpleNamespace(user=user, headers={"Idempotency-Key": str(uuid4())}, path="/join")
    payload = {"code": "CLS2026"}
    now = datetime.now(UTC)

    # Non-STUDENT rejected -> 403 (TC_US2_03_001)
    with (
        patch(
            "apps.courses.services.enrollments.require_role",
            side_effect=CoreAPIError("PERMISSION_DENIED", "Chỉ sinh viên", 403),
        ),
        pytest.raises(CoreAPIError) as role_exc,
    ):
        enrollment_service.join_class(request, payload)
    assert role_exc.value.status_code == 403

    # Unknown class code -> Http404 (TC_US2_03_004)
    with (
        patch("apps.courses.services.enrollments.require_role"),
        patch("apps.courses.services.enrollments.code_hash", return_value="hash-missing"),
        patch("apps.courses.services.enrollments.require_key", return_value=str(uuid4())),
        patch("apps.courses.services.enrollments.receipt_scope", return_value={"s": "1"}),
        patch("apps.courses.services.enrollments.lookup_receipt", return_value=None),
        patch(
            "apps.courses.services.enrollments.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch("apps.courses.services.enrollments.ClassSection.objects"),
        patch("apps.courses.services.enrollments.get_object_or_404", side_effect=Http404),
        pytest.raises(Http404),
    ):
        enrollment_service.join_class(request, payload)

    # Completed receipt replay calls require_read and returns cached response
    replayed_section = SimpleNamespace(pk=uuid4())
    completed_receipt = SimpleNamespace(status="COMPLETED", scope_id=replayed_section.pk)
    with (
        patch("apps.courses.services.enrollments.require_role"),
        patch("apps.courses.services.enrollments.code_hash", return_value="hash-ok"),
        patch("apps.courses.services.enrollments.require_key", return_value=str(uuid4())),
        patch("apps.courses.services.enrollments.receipt_scope", return_value={"s": "1"}),
        patch("apps.courses.services.enrollments.lookup_receipt", return_value=completed_receipt),
        patch(
            "apps.courses.services.enrollments.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch("apps.courses.services.enrollments.lock_class", return_value=replayed_section),
        patch("apps.courses.services.enrollments.begin_receipt", return_value=completed_receipt),
        patch("apps.courses.services.enrollments.require_read") as mock_read,
        patch("apps.courses.services.enrollments.replay_response", return_value="replayed-201"),
    ):
        assert enrollment_service.join_class(request, payload) == "replayed-201"
    mock_read.assert_called_once_with(request, replayed_section)

    # Closed class -> 409 CLASS_NOT_OPEN
    closed_section = SimpleNamespace(
        pk=uuid4(), status="CLOSED", join_code_expires_at=now + timedelta(days=1)
    )
    with (
        patch("apps.courses.services.enrollments.require_role"),
        patch("apps.courses.services.enrollments.code_hash", return_value="hash-closed"),
        patch("apps.courses.services.enrollments.require_key", return_value=str(uuid4())),
        patch("apps.courses.services.enrollments.receipt_scope", return_value={"s": "1"}),
        patch("apps.courses.services.enrollments.lookup_receipt", return_value=None),
        patch(
            "apps.courses.services.enrollments.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch("apps.courses.services.enrollments.ClassSection.objects"),
        patch("apps.courses.services.enrollments.get_object_or_404", return_value=closed_section),
        patch(
            "apps.courses.services.enrollments.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        pytest.raises(CoreAPIError) as closed_exc,
    ):
        enrollment_service.join_class(request, payload)
    assert closed_exc.value.status_code == 409
    assert closed_exc.value.code == "CLASS_NOT_OPEN"

    # Expiry BVA: None, now, now - 1s -> 409 ACCESS_CODE_EXPIRED (TC_US2_03_010)
    for bad_expiry in (None, now, now - timedelta(seconds=1)):
        exp_section = SimpleNamespace(pk=uuid4(), status="OPEN", join_code_expires_at=bad_expiry)
        with (
            patch("apps.courses.services.enrollments.require_role"),
            patch("apps.courses.services.enrollments.code_hash", return_value="hash-exp"),
            patch("apps.courses.services.enrollments.require_key", return_value=str(uuid4())),
            patch("apps.courses.services.enrollments.receipt_scope", return_value={"s": "1"}),
            patch("apps.courses.services.enrollments.lookup_receipt", return_value=None),
            patch(
                "apps.courses.services.enrollments.transaction.atomic",
                side_effect=lambda: nullcontext(),
            ),
            patch("apps.courses.services.enrollments.ClassSection.objects"),
            patch("apps.courses.services.enrollments.get_object_or_404", return_value=exp_section),
            patch(
                "apps.courses.services.enrollments.begin_receipt",
                return_value=SimpleNamespace(status="IN_PROGRESS"),
            ),
            patch("apps.courses.services.enrollments.timezone.now", return_value=now),
            pytest.raises(CoreAPIError) as exp_exc,
        ):
            enrollment_service.join_class(request, payload)
        assert exp_exc.value.status_code == 409
        assert exp_exc.value.code == "ACCESS_CODE_EXPIRED"

    # Inactive enrollment (LEFT / REMOVED) -> 409 ENROLLMENT_INACTIVE
    open_section = SimpleNamespace(
        pk=uuid4(), status="OPEN", join_code_expires_at=now + timedelta(seconds=1)
    )
    inactive_enr = SimpleNamespace(status="REMOVED")
    with (
        patch("apps.courses.services.enrollments.require_role"),
        patch("apps.courses.services.enrollments.code_hash", return_value="hash-ok"),
        patch("apps.courses.services.enrollments.require_key", return_value=str(uuid4())),
        patch("apps.courses.services.enrollments.receipt_scope", return_value={"s": "1"}),
        patch("apps.courses.services.enrollments.lookup_receipt", return_value=None),
        patch(
            "apps.courses.services.enrollments.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch("apps.courses.services.enrollments.ClassSection.objects"),
        patch("apps.courses.services.enrollments.get_object_or_404", return_value=open_section),
        patch(
            "apps.courses.services.enrollments.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.courses.services.enrollments.timezone.now", return_value=now),
        patch(
            "apps.courses.services.enrollments.Enrollment.objects.get_or_create",
            return_value=(inactive_enr, False),
        ),
        pytest.raises(CoreAPIError) as inact_exc,
    ):
        enrollment_service.join_class(request, payload)
    assert inact_exc.value.status_code == 409
    assert inact_exc.value.code == "ENROLLMENT_INACTIVE"

    # First join (created=True) -> 201 + activity; re-join (created=False) -> 200 without activity
    active_enr = SimpleNamespace(pk=uuid4(), status="ACTIVE")
    for created_flag, expected_status in ((True, 201), (False, 200)):
        receipt = SimpleNamespace(status="IN_PROGRESS")
        with (
            patch("apps.courses.services.enrollments.require_role"),
            patch("apps.courses.services.enrollments.code_hash", return_value="hash-ok"),
            patch("apps.courses.services.enrollments.require_key", return_value=str(uuid4())),
            patch("apps.courses.services.enrollments.receipt_scope", return_value={"s": "1"}),
            patch("apps.courses.services.enrollments.lookup_receipt", return_value=None),
            patch(
                "apps.courses.services.enrollments.transaction.atomic",
                side_effect=lambda: nullcontext(),
            ),
            patch("apps.courses.services.enrollments.ClassSection.objects"),
            patch("apps.courses.services.enrollments.get_object_or_404", return_value=open_section),
            patch("apps.courses.services.enrollments.begin_receipt", return_value=receipt),
            patch("apps.courses.services.enrollments.timezone.now", return_value=now),
            patch(
                "apps.courses.services.enrollments.Enrollment.objects.get_or_create",
                return_value=(active_enr, created_flag),
            ),
            patch(
                "apps.courses.services.enrollments.EnrollmentSerializer",
                return_value=SimpleNamespace(data={"id": str(active_enr.pk)}),
            ),
            patch("apps.courses.services.enrollments.record_activity") as mock_act,
            patch(
                "apps.courses.services.enrollments.finish_receipt",
                return_value=f"status-{expected_status}",
            ) as mock_fin,
        ):
            res = enrollment_service.join_class(request, payload)
        assert res == f"status-{expected_status}"
        if created_flag:
            mock_act.assert_called_once()
        else:
            mock_act.assert_not_called()
        mock_fin.assert_called_once_with(
            receipt,
            {"id": str(active_enr.pk)},
            status=expected_status,
            message="Bạn đã tham gia lớp học.",
        )
