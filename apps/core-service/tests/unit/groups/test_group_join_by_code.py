"""Unit tests for US1-04 joining a study group by invite code."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.http import Http404

from apps.courses.serializers.enrollments import JoinCodeSerializer
from apps.groups.services import members as member_service
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


@pytest.mark.case_id("TC_US1_04_005")
def test_join_code_serializer_validates_bounds_and_extra_fields():
    assert JoinCodeSerializer(data={"code": "A"}).is_valid()
    assert JoinCodeSerializer(data={"code": "X" * 100}).is_valid()
    for bad in [{}, {"code": ""}, {"code": "X" * 101}, {"code": "ABC", "extra": 1}]:
        assert not JoinCodeSerializer(data=bad).is_valid(), f"Expected invalid for {bad}"


@pytest.mark.case_id("TC_US1_04_009", "TC_US1_04_010")
def test_require_capacity_covers_archived_and_max_size_boundaries():
    section = SimpleNamespace(group_max_size=5)
    archived_group = SimpleNamespace(status="ARCHIVED")

    with pytest.raises(CoreAPIError) as arch_exc:
        member_service.require_capacity(section, archived_group)
    assert arch_exc.value.status_code == 409
    assert arch_exc.value.code == "GROUP_ARCHIVED"

    active_group = SimpleNamespace(status="ACTIVE")
    with patch("apps.groups.services.members.GroupMember.objects.filter") as mock_filter:
        mock_filter.return_value.count.return_value = 4  # max - 1 -> allowed
        member_service.require_capacity(section, active_group)

        mock_filter.return_value.count.return_value = 5  # at max -> 409 GROUP_FULL
        with pytest.raises(CoreAPIError) as full_exc:
            member_service.require_capacity(section, active_group)
    assert full_exc.value.status_code == 409
    assert full_exc.value.code == "GROUP_FULL"


@pytest.mark.case_id(
    "TC_US1_04_002",
    "TC_US1_04_003",
    "TC_US1_04_004",
    "TC_US1_04_006",
    "TC_US1_04_008",
    "TC_US1_04_009",
    "TC_US1_04_011",
    "TC_US1_04_012",
)
def test_join_group_service_covers_guards_expiry_capacity_replay_and_happy_path():
    user = SimpleNamespace(id=uuid4())
    request = SimpleNamespace(user=user, headers={"Idempotency-Key": str(uuid4())}, path="/join")
    payload = {"code": "JOIN2026"}
    now = datetime.now(UTC)

    # Non-STUDENT blocked (TC_US1_04_002)
    with (
        patch(
            "apps.groups.services.members.require_role",
            side_effect=CoreAPIError("PERMISSION_DENIED", "Chỉ sinh viên", 403),
        ),
        pytest.raises(CoreAPIError) as role_exc,
    ):
        member_service.join_group(request, payload)
    assert role_exc.value.status_code == 403

    # Missing/non-UUID Idempotency-Key blocked (TC_US1_04_012)
    with (
        patch("apps.groups.services.members.require_role"),
        patch(
            "apps.groups.services.members.require_key",
            side_effect=CoreAPIError("VALIDATION_ERROR", "Cần UUID", 400),
        ),
        pytest.raises(CoreAPIError) as key_exc,
    ):
        member_service.join_group(request, payload)
    assert key_exc.value.status_code == 400

    # Non-existent invite code raises Http404 (TC_US1_04_004)
    with (
        patch("apps.groups.services.members.require_role"),
        patch("apps.groups.services.members.require_key", return_value=str(uuid4())),
        patch("apps.groups.services.members.receipt_scope", return_value={"scope": "s"}),
        patch("apps.groups.services.members.lookup_receipt", return_value=None),
        patch("apps.groups.services.members.StudyGroup.objects"),
        patch("apps.groups.services.members.get_object_or_404", side_effect=Http404),
        pytest.raises(Http404),
    ):
        member_service.join_group(request, payload)

    section = SimpleNamespace(pk=uuid4(), group_max_size=5)
    enrollment = SimpleNamespace(pk=uuid4(), user_id=user.id)
    valid_hash = "hashed-join2026"

    # Expired invite code -> 409 ACCESS_CODE_EXPIRED (TC_US1_04_006)
    expired_group = SimpleNamespace(
        pk=uuid4(),
        status="ACTIVE",
        invite_code_hash=valid_hash,
        invite_expires_at=now - timedelta(seconds=1),
    )
    with (
        patch("apps.groups.services.members.require_role"),
        patch("apps.groups.services.members.require_key", return_value=str(uuid4())),
        patch("apps.groups.services.members.receipt_scope", return_value={"scope": "s"}),
        patch("apps.groups.services.members.lookup_receipt", return_value=None),
        patch("apps.groups.services.members.StudyGroup.objects"),
        patch("apps.groups.services.members.get_object_or_404", return_value=expired_group),
        patch("apps.groups.services.members.code_hash", return_value=valid_hash),
        patch("apps.groups.services.members.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.groups.services.members.lock_group", return_value=(section, expired_group)),
        patch(
            "apps.groups.services.members.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.groups.services.members.active_enrollment", return_value=enrollment),
        patch("apps.groups.services.members.require_open"),
        pytest.raises(CoreAPIError) as exp_exc,
    ):
        member_service.join_group(request, payload)
    assert exp_exc.value.status_code == 409
    assert exp_exc.value.code == "ACCESS_CODE_EXPIRED"

    # Already in an active group in same class -> 409 ALREADY_IN_GROUP (TC_US1_04_008/011)
    active_group = SimpleNamespace(
        pk=uuid4(),
        status="ACTIVE",
        invite_code_hash=valid_hash,
        invite_expires_at=now + timedelta(hours=1),
    )
    with (
        patch("apps.groups.services.members.require_role"),
        patch("apps.groups.services.members.require_key", return_value=str(uuid4())),
        patch("apps.groups.services.members.receipt_scope", return_value={"scope": "s"}),
        patch("apps.groups.services.members.lookup_receipt", return_value=None),
        patch("apps.groups.services.members.StudyGroup.objects"),
        patch("apps.groups.services.members.get_object_or_404", return_value=active_group),
        patch("apps.groups.services.members.code_hash", return_value=valid_hash),
        patch("apps.groups.services.members.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.groups.services.members.lock_group", return_value=(section, active_group)),
        patch(
            "apps.groups.services.members.begin_receipt",
            return_value=SimpleNamespace(status="IN_PROGRESS"),
        ),
        patch("apps.groups.services.members.active_enrollment", return_value=enrollment),
        patch("apps.groups.services.members.require_open"),
        patch("apps.groups.services.members.GroupMember.objects") as mock_gm,
    ):
        mock_gm.filter.return_value.exists.return_value = True
        with pytest.raises(CoreAPIError) as dup_exc:
            member_service.join_group(request, payload)
    assert dup_exc.value.status_code == 409
    assert dup_exc.value.code == "ALREADY_IN_GROUP"

    # Idempotency replay skips duplicate creation (TC_US1_04_011)
    completed_saved = SimpleNamespace(
        status="COMPLETED", response_body={"data": {"id": str(active_group.pk)}}
    )
    with (
        patch("apps.groups.services.members.require_role"),
        patch("apps.groups.services.members.require_key", return_value=str(uuid4())),
        patch("apps.groups.services.members.receipt_scope", return_value={"scope": "s"}),
        patch("apps.groups.services.members.lookup_receipt", return_value=completed_saved),
        patch("apps.groups.services.members.get_object_or_404", return_value=active_group),
        patch("apps.groups.services.members.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.groups.services.members.lock_group", return_value=(section, active_group)),
        patch("apps.groups.services.members.begin_receipt", return_value=completed_saved),
        patch("apps.groups.services.members.actor_roles", return_value={"STUDENT"}),
        patch("apps.groups.services.members.require_group_read") as mock_read,
        patch("apps.groups.services.members.replay_response", return_value="replayed") as mock_rep,
        patch("apps.groups.services.members.GroupMember.objects") as mock_gm,
    ):
        assert member_service.join_group(request, payload) == "replayed"
    mock_read.assert_called_once()
    mock_rep.assert_called_once_with(completed_saved)
    mock_gm.create.assert_not_called()

    # Happy path creates GroupMember, cancels join requests, publishes membership (TC_US1_04_003)
    in_prog_receipt = SimpleNamespace(status="IN_PROGRESS")
    with (
        patch("apps.groups.services.members.require_role"),
        patch("apps.groups.services.members.require_key", return_value=str(uuid4())),
        patch("apps.groups.services.members.receipt_scope", return_value={"scope": "s"}),
        patch("apps.groups.services.members.lookup_receipt", return_value=None),
        patch("apps.groups.services.members.StudyGroup.objects"),
        patch("apps.groups.services.members.get_object_or_404", return_value=active_group),
        patch("apps.groups.services.members.code_hash", return_value=valid_hash),
        patch("apps.groups.services.members.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.groups.services.members.lock_group", return_value=(section, active_group)),
        patch("apps.groups.services.members.begin_receipt", return_value=in_prog_receipt),
        patch("apps.groups.services.members.active_enrollment", return_value=enrollment),
        patch("apps.groups.services.members.require_open"),
        patch("apps.groups.services.members.require_capacity"),
        patch("apps.groups.services.members.GroupMember.objects") as mock_gm,
        patch("apps.groups.services.join_requests.cancel_pending_join_requests") as mock_cancel,
        patch("apps.groups.services.members.publish_membership") as mock_pub,
        patch("apps.groups.services.members.GroupSerializer") as mock_ser,
        patch(
            "apps.groups.services.members.finish_receipt", return_value="created-201"
        ) as mock_fin,
    ):
        mock_gm.filter.return_value.exists.return_value = False
        mock_ser.return_value.data = {"id": str(active_group.pk)}
        res = member_service.join_group(request, payload)
    assert res == "created-201"
    mock_gm.create.assert_called_once_with(
        class_section=section, group=active_group, enrollment=enrollment
    )
    mock_cancel.assert_called_once()
    mock_pub.assert_called_once_with(section, active_group, user.id, "group.member.joined")
    mock_fin.assert_called_once()
