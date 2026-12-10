"""Unit tests for US3-02 task permissions, BlockSerializer BVA, and block/unblock workflow."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from rest_framework.exceptions import NotFound

from apps.tasks.permissions import require_member_fields, require_task_writer
from apps.tasks.serializers.tasks import BlockSerializer, TaskVersionSerializer
from apps.tasks.services.mutations import check_version
from apps.tasks.services.workflow import block_task
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


def _make_task(
    *, state_group="IN_PROGRESS", version=1, assigned=False, archived=None, deleted=None
):
    assignments = MagicMock()
    assignments.filter.return_value.exists.return_value = assigned
    return SimpleNamespace(
        pk=uuid4(),
        version=version,
        state=SimpleNamespace(group=state_group),
        assignments=assignments,
        archived_at=archived,
        deleted_at=deleted,
    )


def _make_project(*, archived=None, deleted=None):
    return SimpleNamespace(pk=uuid4(), archived_at=archived, deleted_at=deleted)


@pytest.mark.case_id(
    "TC_US3_02_001",
    "TC_US3_02_002",
    "TC_US3_02_003",
    "TC_US3_02_004",
    "TC_US1_03_003",
    "TC_US1_03_018",
    "TC_US2_04_005",
)
def test_require_task_writer_covers_all_permission_and_readonly_branches():
    actor = SimpleNamespace(id=uuid4())
    project = _make_project()
    open_task = _make_task(assigned=False)

    # Non-member -> NotFound (404)
    with patch("apps.tasks.permissions.active_member", return_value=None), pytest.raises(NotFound):
        require_task_writer(project, actor, open_task)

    # Regular MEMBER with leader_only=True -> 403 LEADER_PERMISSION_REQUIRED
    member = SimpleNamespace(role="MEMBER")
    with (
        patch("apps.tasks.permissions.active_member", return_value=member),
        pytest.raises(CoreAPIError) as leader_exc,
    ):
        require_task_writer(project, actor, open_task, leader_only=True)
    assert leader_exc.value.status_code == 403
    assert leader_exc.value.code == "LEADER_PERMISSION_REQUIRED"

    # Regular MEMBER with task=None -> 403 PERMISSION_DENIED
    with (
        patch("apps.tasks.permissions.active_member", return_value=member),
        pytest.raises(CoreAPIError) as no_task_exc,
    ):
        require_task_writer(project, actor, None)
    assert no_task_exc.value.code == "PERMISSION_DENIED"

    # Regular MEMBER not assigned to task -> 403 PERMISSION_DENIED
    with (
        patch("apps.tasks.permissions.active_member", return_value=member),
        pytest.raises(CoreAPIError) as unassigned_exc,
    ):
        require_task_writer(project, actor, open_task)
    assert unassigned_exc.value.code == "PERMISSION_DENIED"

    # Assigned MEMBER on open task -> allowed
    assigned_task = _make_task(assigned=True)
    with patch("apps.tasks.permissions.active_member", return_value=member):
        assert require_task_writer(project, actor, assigned_task) is member

    # LEADER on unassigned open task -> allowed
    leader = SimpleNamespace(role="LEADER")
    with patch("apps.tasks.permissions.active_member", return_value=leader):
        assert require_task_writer(project, actor, open_task, leader_only=True) is leader

    # Read-only project -> 400 INVALID_OPERATION
    archived_project = _make_project(archived=datetime.now(UTC))
    with (
        patch("apps.tasks.permissions.active_member", return_value=leader),
        pytest.raises(CoreAPIError) as ro_proj_exc,
    ):
        require_task_writer(archived_project, actor, open_task)
    assert ro_proj_exc.value.code == "INVALID_OPERATION"

    # Archived task rejected when archived=False, allowed when archived=True
    archived_task = _make_task(archived=datetime.now(UTC))
    with patch("apps.tasks.permissions.active_member", return_value=leader):
        with pytest.raises(CoreAPIError) as ro_task_exc:
            require_task_writer(project, actor, archived_task, archived=False)
        assert ro_task_exc.value.code == "INVALID_OPERATION"
        assert require_task_writer(project, actor, archived_task, archived=True) is leader

    # Deleted task rejected when deleted=False, allowed when deleted=True
    deleted_task = _make_task(deleted=datetime.now(UTC))
    with patch("apps.tasks.permissions.active_member", return_value=leader):
        with pytest.raises(CoreAPIError) as del_task_exc:
            require_task_writer(project, actor, deleted_task, deleted=False)
        assert del_task_exc.value.code == "INVALID_OPERATION"
        assert require_task_writer(project, actor, deleted_task, deleted=True) is leader


def test_require_member_fields_restricts_member_and_allows_leader():
    leader = SimpleNamespace(role="LEADER")
    member = SimpleNamespace(role="MEMBER")
    allowed = {"title", "description_html"}

    require_member_fields(leader, {"title": "x", "priority": "HIGH"}, allowed)
    require_member_fields(member, {"title": "x"}, allowed)

    with pytest.raises(CoreAPIError) as exc_info:
        require_member_fields(member, {"title": "x", "priority": "HIGH", "due_date": None}, allowed)
    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "LEADER_PERMISSION_REQUIRED"
    assert [d["field"] for d in exc_info.value.details] == ["due_date", "priority"]


@pytest.mark.case_id("TC_US3_02_005", "TC_US3_02_006", "TC_US3_02_007")
def test_block_serializer_bva_and_unblock_flag_validation():
    # Missing, empty, whitespace-only, > 10000 rejected
    for bad_payload in [
        {"expected_version": 1},
        {"expected_version": 1, "blocked_reason": ""},
        {"expected_version": 1, "blocked_reason": "   \t\n  "},
        {"expected_version": 1, "blocked_reason": "x" * 10001},
        {"expected_version": 0, "blocked_reason": "Valid"},
        {"expected_version": 1, "blocked_reason": "Valid", "is_blocked": False},
    ]:
        ser = BlockSerializer(data=bad_payload)
        assert not ser.is_valid(), f"Expected invalid for {bad_payload}"

    # Boundary valid values: len=1, len=10000, is_blocked=True
    for good_payload in [
        {"expected_version": 1, "blocked_reason": "x"},
        {"expected_version": 1, "blocked_reason": "x" * 10000, "is_blocked": True},
    ]:
        ser = BlockSerializer(data=good_payload)
        assert ser.is_valid(), ser.errors

    assert TaskVersionSerializer(data={"expected_version": 1}).is_valid()
    assert not TaskVersionSerializer(data={"expected_version": 0}).is_valid()


@pytest.mark.case_id(
    "TC_US3_02_001", "TC_US3_02_002", "TC_US3_02_008", "TC_US3_02_009", "TC_US3_02_010"
)
def test_check_version_and_block_unblock_workflow():
    task = _make_task(state_group="IN_PROGRESS", version=2)
    check_version(task, 2)
    with pytest.raises(CoreAPIError) as ver_exc:
        check_version(task, 1)
    assert ver_exc.value.status_code == 409
    assert ver_exc.value.code == "VERSION_CONFLICT"

    actor = SimpleNamespace(id=uuid4())
    project = _make_project()

    # Completed or Cancelled tasks cannot be blocked (TC_US3_02_008)
    for terminal_group in ("COMPLETED", "CANCELLED"):
        done_task = _make_task(state_group=terminal_group, version=1)
        with (
            patch(
                "apps.tasks.services.workflow.transaction.atomic", side_effect=lambda: nullcontext()
            ),
            patch("apps.tasks.services.workflow.lock_task", return_value=(project, done_task)),
            patch("apps.tasks.services.workflow.require_task_writer"),
            pytest.raises(CoreAPIError) as term_exc,
        ):
            block_task(
                actor,
                done_task.pk,
                {"expected_version": 1, "blocked_reason": "Blocked late"},
                blocked=True,
            )
        assert term_exc.value.code == "INVALID_OPERATION"

    # Block OPEN task (TC_US3_02_001 / TC_US3_02_002)
    open_task = _make_task(state_group="IN_PROGRESS", version=1)
    with (
        patch("apps.tasks.services.workflow.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.workflow.lock_task", return_value=(project, open_task)),
        patch("apps.tasks.services.workflow.require_task_writer"),
        patch("apps.tasks.services.workflow.persist_task") as mock_persist,
        patch("apps.tasks.services.workflow.task_queryset") as mock_qs,
        patch("apps.tasks.services.workflow.serialize_tasks", return_value={"is_blocked": True}),
    ):
        resp = block_task(
            actor,
            open_task.pk,
            {"expected_version": 1, "blocked_reason": "Chờ API"},
            blocked=True,
        )
    assert resp.status_code == 200
    mock_persist.assert_called_once_with(
        project,
        actor,
        open_task,
        {"is_blocked": True, "blocked_reason": "Chờ API"},
        event_type="task.blocked",
    )
    mock_qs.return_value.get.assert_called_once_with(pk=open_task.pk)

    # Unblock clears blocked_reason (TC_US3_02_010)
    with (
        patch("apps.tasks.services.workflow.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.workflow.lock_task", return_value=(project, open_task)),
        patch("apps.tasks.services.workflow.require_task_writer"),
        patch("apps.tasks.services.workflow.persist_task") as mock_persist_unblock,
        patch("apps.tasks.services.workflow.task_queryset"),
        patch("apps.tasks.services.workflow.serialize_tasks", return_value={"is_blocked": False}),
    ):
        resp_unblock = block_task(
            actor,
            open_task.pk,
            {"expected_version": 1},
            blocked=False,
        )
    assert resp_unblock.status_code == 200
    mock_persist_unblock.assert_called_once_with(
        project,
        actor,
        open_task,
        {"is_blocked": False, "blocked_reason": None},
        event_type="task.unblocked",
    )
