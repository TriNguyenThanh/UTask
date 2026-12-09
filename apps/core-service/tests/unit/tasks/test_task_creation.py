"""Unit tests for US-04 task creation serializers, link validation, and idempotency."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from apps.tasks.queries.my_work import business_today
from apps.tasks.serializers.tasks import (
    CreateTaskSerializer,
    PatchTaskSerializer,
    SubtaskSerializer,
)
from apps.tasks.services.creation import create_task, validate_links
from common.content import clean_content
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


@pytest.mark.case_id(
    "TC_US04_007",
    "TC_US04_008",
    "TC_US04_009",
    "TC_US04_010",
    "TC_G15_06_005",
    "TC_G15_06_008",
    "TC_G15_06_009",
)
def test_create_task_serializer_bva_and_ep():
    valid_due_date = (business_today() + timedelta(days=1)).isoformat()

    # Title BVA: empty / 301 fail; 1 / 300 pass
    for bad_title in ["", "A" * 301]:
        assert not CreateTaskSerializer(
            data={"title": bad_title, "due_date": valid_due_date}
        ).is_valid()
    for good_title in ["A", "A" * 300]:
        assert CreateTaskSerializer(
            data={"title": good_title, "due_date": valid_due_date}
        ).is_valid()

    # Story points BVA: -1 / 2^31 fail; 0 / None / 2^31-1 pass
    for bad_sp in [-1, 2147483648]:
        assert not CreateTaskSerializer(
            data={"title": "T", "due_date": valid_due_date, "story_points": bad_sp}
        ).is_valid()
    for good_sp in [0, None, 2147483647]:
        assert CreateTaskSerializer(
            data={"title": "T", "due_date": valid_due_date, "story_points": good_sp}
        ).is_valid()

    # Enum EP: TASK/BUG/STORY valid; EPIC or bad priority invalid
    for task_type in ["TASK", "BUG", "STORY"]:
        assert CreateTaskSerializer(
            data={"title": "T", "due_date": valid_due_date, "type": task_type}
        ).is_valid()
    assert not CreateTaskSerializer(
        data={"title": "T", "due_date": valid_due_date, "type": "EPIC"}
    ).is_valid()
    assert not CreateTaskSerializer(
        data={"title": "T", "due_date": valid_due_date, "priority": "SUPER_URGENT"}
    ).is_valid()

    # Assignee / label list BVA: 0 and 100 pass; 101 fail
    assert CreateTaskSerializer(
        data={"title": "T", "due_date": valid_due_date, "assignee_ids": []}
    ).is_valid()
    hundred = [str(uuid4()) for _ in range(100)]
    hundred_one = [*hundred, str(uuid4())]
    assert CreateTaskSerializer(
        data={"title": "T", "due_date": valid_due_date, "assignee_ids": hundred}
    ).is_valid()
    bad_assignees = CreateTaskSerializer(
        data={"title": "T", "due_date": valid_due_date, "assignee_ids": hundred_one}
    )
    assert not bad_assignees.is_valid()
    assert "không được vượt quá 100" in str(bad_assignees.errors)
    assert not CreateTaskSerializer(
        data={"title": "T", "due_date": valid_due_date, "label_ids": hundred_one}
    ).is_valid()

    # StrictInputSerializer rejects unknown extra fields
    assert not CreateTaskSerializer(
        data={"title": "T", "due_date": valid_due_date, "unknown_field": 1}
    ).is_valid()

    # PatchTaskSerializer & SubtaskSerializer remain flexible for clearing/inheriting due_date
    assert PatchTaskSerializer(data={"expected_version": 1, "title": "Updated"}).is_valid()
    assert PatchTaskSerializer(data={"expected_version": 1, "due_date": None}).is_valid()
    assert PatchTaskSerializer(data={"expected_version": 1, "due_date": "2020-01-01"}).is_valid()
    assert not PatchTaskSerializer(data={"expected_version": 0}).is_valid()
    assert SubtaskSerializer(data={"title": "Subtask"}).is_valid()


@pytest.mark.case_id("G15-6-AC2", "G15-6-AC6", "TC_G15_06_002", "TC_G15_06_006")
def test_create_task_serializer_requires_non_past_due_date(monkeypatch):
    monkeypatch.setattr("apps.tasks.serializers.tasks.business_today", lambda: date(2026, 12, 9))

    missing = CreateTaskSerializer(data={"title": "Thiếu hạn"})
    assert not missing.is_valid()
    assert "due_date" in missing.errors

    null_due = CreateTaskSerializer(data={"title": "Hạn null", "due_date": None})
    assert not null_due.is_valid()
    assert "due_date" in null_due.errors

    past_due = CreateTaskSerializer(data={"title": "Hạn quá khứ", "due_date": "2026-12-08"})
    assert not past_due.is_valid()
    assert "Thời hạn công việc không được nhỏ hơn hôm nay." in str(past_due.errors["due_date"])

    today_due = CreateTaskSerializer(data={"title": "Hạn hôm nay", "due_date": "2026-12-09"})
    assert today_due.is_valid(), today_due.errors

    future_due = CreateTaskSerializer(data={"title": "Hạn tương lai", "due_date": "2026-12-10"})
    assert future_due.is_valid(), future_due.errors


@pytest.mark.case_id("TC_US04_005", "TC_US04_006", "TC_G15_06_004", "TC_G15_06_010")
def test_validate_links_covers_all_state_epic_assignee_and_label_branches():
    project = SimpleNamespace(pk=uuid4())
    default_state = SimpleNamespace(pk=uuid4())
    explicit_state = SimpleNamespace(pk=uuid4())
    active_user = uuid4()
    outsider_user = uuid4()
    valid_epic = uuid4()
    valid_label = uuid4()

    facts = {
        "states": {explicit_state.pk: explicit_state, default_state.pk: default_state},
        "default_state": default_state,
        "epics": {valid_epic},
        "assignees": {active_user},
        "labels": {valid_label},
    }

    # Explicit state + valid epic + active assignee + valid label
    state, assignees, labels = validate_links(
        project,
        {
            "state_id": explicit_state.pk,
            "epic_id": valid_epic,
            "assignee_ids": [active_user],
            "label_ids": [valid_label],
        },
        facts=facts,
    )
    assert state is explicit_state
    assert assignees == {active_user}
    assert labels == {valid_label}

    # Omitted state falls back to default_state
    state_default, _, _ = validate_links(project, {}, facts=facts)
    assert state_default is default_state

    # Unknown state -> 422 VALIDATION_ERROR
    with pytest.raises(CoreAPIError) as state_exc:
        validate_links(project, {"state_id": uuid4()}, facts=facts)
    assert state_exc.value.status_code == 422
    assert state_exc.value.code == "VALIDATION_ERROR"

    # Unknown epic -> 422 VALIDATION_ERROR
    with pytest.raises(CoreAPIError) as epic_exc:
        validate_links(project, {"epic_id": uuid4()}, facts=facts)
    assert epic_exc.value.code == "VALIDATION_ERROR"

    # Non-member or inactive assignee -> 422 MEMBER_NOT_ACTIVE (TC_US04_005 / TC_US04_006)
    with pytest.raises(CoreAPIError) as assignee_exc:
        validate_links(project, {"assignee_ids": [outsider_user]}, facts=facts)
    assert assignee_exc.value.status_code == 422
    assert assignee_exc.value.code == "MEMBER_NOT_ACTIVE"

    # Unknown label -> 422 VALIDATION_ERROR
    with pytest.raises(CoreAPIError) as label_exc:
        validate_links(project, {"label_ids": [uuid4()]}, facts=facts)
    assert label_exc.value.code == "VALIDATION_ERROR"


@pytest.mark.case_id("TC_US04_001", "TC_US04_003", "TC_US04_012", "TC_G15_06_001", "TC_G15_06_003")
def test_create_task_service_handles_leader_guard_creation_and_replay():
    actor = SimpleNamespace(id=uuid4())
    project = SimpleNamespace(pk=uuid4())
    payload = {"title": "Tạo API", "assignee_ids": []}
    scope = {"actor": str(actor.id), "key": "k-task-1"}
    receipt = SimpleNamespace(id=uuid4())

    # Member rejected by require_task_writer(leader_only=True)
    with (
        patch("apps.tasks.services.creation.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.creation.lock_project", return_value=project),
        patch(
            "apps.tasks.services.creation.require_task_writer",
            side_effect=CoreAPIError("LEADER_PERMISSION_REQUIRED", "Chỉ trưởng nhóm", 403),
        ),
        pytest.raises(CoreAPIError) as guard_exc,
    ):
        create_task(actor, project.pk, payload, scope)
    assert guard_exc.value.code == "LEADER_PERMISSION_REQUIRED"

    # Replay path skips create_tasks_locked
    with (
        patch("apps.tasks.services.creation.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.creation.lock_project", return_value=project),
        patch("apps.tasks.services.creation.require_task_writer"),
        patch("apps.tasks.services.creation.claim_receipt", return_value=(receipt, False)),
        patch("apps.tasks.services.creation.replay_response", return_value="replayed") as mock_rep,
        patch("apps.tasks.services.creation.create_tasks_locked") as mock_locked,
    ):
        assert create_task(actor, project.pk, payload, scope) == "replayed"
    mock_rep.assert_called_once_with(receipt)
    mock_locked.assert_not_called()

    # Fresh path creates task and saves 201 receipt
    created = SimpleNamespace(pk=uuid4())
    with (
        patch("apps.tasks.services.creation.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.creation.lock_project", return_value=project),
        patch("apps.tasks.services.creation.require_task_writer"),
        patch("apps.tasks.services.creation.claim_receipt", return_value=(receipt, True)),
        patch(
            "apps.tasks.services.creation.create_tasks_locked", return_value=[created]
        ) as mock_locked,
        patch("apps.tasks.services.creation.task_queryset", return_value=MagicMock()),
        patch("apps.tasks.services.creation.serialize_tasks", return_value={"code": "UTK-1"}),
        patch("apps.tasks.services.creation.save_receipt", return_value="saved-201") as mock_save,
    ):
        res = create_task(actor, project.pk, payload, scope)
    assert res == "saved-201"
    mock_locked.assert_called_once_with(project, actor, [payload])
    mock_save.assert_called_once_with(
        scope, payload, {"code": "UTK-1"}, status=201, message="Đã tạo công việc."
    )


@pytest.mark.case_id("TC_G15_06_005", "TC_G15_06_012")
def test_create_task_rejects_bad_due_date_format_and_sanitizes_xss_description():
    bad_fmt = CreateTaskSerializer(data={"title": "Task", "due_date": "2026-13-45"})
    assert not bad_fmt.is_valid()
    assert "due_date" in bad_fmt.errors

    html, text, _mentions = clean_content("<p>Mô tả hợp lệ</p><script>alert(1)</script>")
    assert "<script" not in html.lower()
    assert "alert(1)" not in html
    assert text == "Mô tả hợp lệ"
