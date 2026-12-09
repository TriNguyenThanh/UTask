"""Unit tests for US3-01: subtask decomposition payload rules and creation guards.

Nguồn yêu cầu: tests/user_story_3.md (US3-01) và tests/user_story_3_test_cases.xlsx.
Phạm vi: apps/tasks/services/hierarchy.py, apps/tasks/permissions.py,
apps/tasks/serializers/tasks.py::SubtaskSerializer.
"""

from __future__ import annotations

from contextlib import nullcontext
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from apps.tasks.serializers.tasks import SubtaskSerializer
from apps.tasks.services import hierarchy
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


def _make_parent(*, task_type="TASK", due_date=date(2026, 12, 31)):
    return SimpleNamespace(
        pk=uuid4(),
        type=task_type,
        due_date=due_date,
        state_id=uuid4(),
        version=3,
        is_blocked=False,
        archived_at=None,
        deleted_at=None,
    )


@pytest.mark.case_id("TC_US3_01_010")
def test_subtask_serializer_boundaries_and_unknown_fields():
    assert SubtaskSerializer(data={"title": "A"}).is_valid()
    assert SubtaskSerializer(data={"title": "A" * 300}).is_valid()

    for invalid_payload in (
        {},
        {"title": ""},
        {"title": "   \t\n "},
        {"title": "A" * 301},
        {"title": "A", "acceptance_criteria": "x" * 100001},
        {"title": "A", "story_points": -1},
        {"title": "A", "priority": "SUPER_URGENT"},
        {"title": "A", "parent_id": str(uuid4())},
        {"title": "A", "type": "SUBTASK"},
    ):
        assert not SubtaskSerializer(data=invalid_payload).is_valid(), invalid_payload

    serializer = SubtaskSerializer(
        data={"title": "A", "description_html": "", "acceptance_criteria": ""}
    )
    assert serializer.is_valid(), serializer.errors


@pytest.mark.case_id("TC_US3_01_008")
def test_subtask_payload_assigns_member_and_inherits_parent_due_date():
    actor = SimpleNamespace(id=uuid4())
    project = SimpleNamespace(pk=uuid4())
    parent = _make_parent()

    member_item = hierarchy.subtask_payload(
        project,
        actor,
        parent,
        SimpleNamespace(role="MEMBER"),
        {"title": "Viết hàm xác thực", "acceptance_criteria": "Trả về 401 khi token sai."},
    )

    assert member_item["type"] == "SUBTASK"
    assert member_item["parent_id"] == parent.pk
    assert member_item["assignee_ids"] == [actor.id]
    assert member_item["due_date"] == parent.due_date
    assert member_item["story_points"] is None

    leader_item = hierarchy.subtask_payload(
        project,
        actor,
        parent,
        SimpleNamespace(role="LEADER"),
        {"title": "Viết hàm xác thực", "story_points": 5, "due_date": date(2026, 11, 20)},
    )

    assert leader_item["story_points"] == 5
    assert leader_item["due_date"] == date(2026, 11, 20)
    assert "assignee_ids" not in leader_item


@pytest.mark.case_id("TC_US3_01_009")
def test_subtask_payload_rejects_coordination_fields_from_member():
    actor = SimpleNamespace(id=uuid4())
    parent = _make_parent()

    with pytest.raises(CoreAPIError) as exc_info:
        hierarchy.subtask_payload(
            SimpleNamespace(pk=uuid4()),
            actor,
            parent,
            SimpleNamespace(role="MEMBER"),
            {"title": "Subtask", "assignee_ids": [str(uuid4())], "due_date": None},
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "LEADER_PERMISSION_REQUIRED"
    assert [detail["field"] for detail in exc_info.value.details] == ["assignee_ids", "due_date"]


@pytest.mark.case_id("TC_US3_01_011")
def test_create_subtask_rejects_subtask_of_subtask():
    parent = _make_parent(task_type="SUBTASK")

    with (
        patch(
            "apps.tasks.services.hierarchy.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch(
            "apps.tasks.services.hierarchy.lock_task",
            return_value=(SimpleNamespace(pk=uuid4()), parent),
        ),
        patch(
            "apps.tasks.services.hierarchy.require_task_writer",
            return_value=SimpleNamespace(role="MEMBER"),
        ),
        patch("apps.tasks.services.hierarchy.create_tasks_locked") as mock_create,
        pytest.raises(CoreAPIError) as exc_info,
    ):
        hierarchy.create_subtask(
            SimpleNamespace(id=uuid4()), parent.pk, {"title": "Subtask cấp hai"}, "scope"
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.code == "VALIDATION_ERROR"
    mock_create.assert_not_called()


@pytest.mark.case_id("TC_US3_01_013")
def test_create_subtask_replays_receipt_without_creating_duplicate():
    parent = _make_parent()
    receipt = SimpleNamespace(pk=uuid4())
    replayed = object()

    with (
        patch(
            "apps.tasks.services.hierarchy.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch(
            "apps.tasks.services.hierarchy.lock_task",
            return_value=(SimpleNamespace(pk=uuid4()), parent),
        ),
        patch(
            "apps.tasks.services.hierarchy.require_task_writer",
            return_value=SimpleNamespace(role="MEMBER"),
        ),
        patch(
            "apps.tasks.services.hierarchy.claim_receipt", return_value=(receipt, False)
        ) as mock_claim,
        patch(
            "apps.tasks.services.hierarchy.replay_response", return_value=replayed
        ) as mock_replay,
        patch("apps.tasks.services.hierarchy.create_tasks_locked") as mock_create,
        patch("apps.tasks.services.hierarchy.save_receipt") as mock_save,
    ):
        result = hierarchy.create_subtask(
            SimpleNamespace(id=uuid4()), parent.pk, {"title": "Subtask"}, "scope"
        )

    assert result is replayed
    mock_claim.assert_called_once()
    mock_replay.assert_called_once_with(receipt)
    mock_create.assert_not_called()
    mock_save.assert_not_called()


@pytest.mark.case_id("TC_US3_01_012")
def test_create_subtask_keeps_parent_state_untouched():
    actor = SimpleNamespace(id=uuid4())
    project = SimpleNamespace(pk=uuid4())
    parent = _make_parent()
    parent_snapshot = (parent.state_id, parent.version, parent.is_blocked, parent.type)
    created = SimpleNamespace(pk=uuid4())
    payload = {"title": "Subtask", "acceptance_criteria": "Có kiểm thử đơn vị."}

    with (
        patch(
            "apps.tasks.services.hierarchy.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.tasks.services.hierarchy.lock_task", return_value=(project, parent)),
        patch(
            "apps.tasks.services.hierarchy.require_task_writer",
            return_value=SimpleNamespace(role="MEMBER"),
        ),
        patch(
            "apps.tasks.services.hierarchy.claim_receipt",
            return_value=(SimpleNamespace(pk=uuid4()), True),
        ),
        patch(
            "apps.tasks.services.hierarchy.create_tasks_locked", return_value=[created]
        ) as mock_create,
        patch("apps.tasks.services.hierarchy.task_queryset") as mock_queryset,
        patch(
            "apps.tasks.services.hierarchy.serialize_tasks",
            return_value={"id": str(created.pk)},
        ),
        patch("apps.tasks.services.hierarchy.save_receipt", return_value=MagicMock()) as mock_save,
    ):
        hierarchy.create_subtask(actor, parent.pk, payload, "scope")

    assert (parent.state_id, parent.version, parent.is_blocked, parent.type) == parent_snapshot
    mock_queryset.return_value.get.assert_called_once_with(pk=created.pk)
    created_items = mock_create.call_args.args[2]
    assert created_items[0]["type"] == "SUBTASK"
    assert created_items[0]["parent_id"] == parent.pk
    assert mock_save.call_args.kwargs["status"] == 201
