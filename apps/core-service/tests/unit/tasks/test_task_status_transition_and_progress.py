"""Unit tests for G15-10 status transitions, ranking, My Work queries, and progress metrics."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from apps.projects.metrics import metric_totals, metric_totals_and_groups
from apps.tasks.serializers.my_work import MyTasksQuerySerializer
from apps.tasks.serializers.tasks import TransitionSerializer
from apps.tasks.services.workflow import rank_for_position, transition_task
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


@pytest.mark.case_id("TC_G15_10_001", "TC_G15_10_002", "TC_G15_10_008")
def test_transition_and_my_tasks_serializers_validate_bounds_and_choices():
    state_id = str(uuid4())
    assert TransitionSerializer(
        data={"expected_version": 1, "target_state_id": state_id}
    ).is_valid()
    for bad in [
        {},
        {"expected_version": 0, "target_state_id": state_id},
        {"expected_version": 1, "target_state_id": "not-a-uuid"},
        {"expected_version": 1, "target_state_id": state_id, "extra": 1},
    ]:
        assert not TransitionSerializer(data=bad).is_valid(), f"Expected invalid for {bad}"

    assert MyTasksQuerySerializer(data={}).is_valid()
    assert MyTasksQuerySerializer(
        data={
            "page_size": 1,
            "due_bucket": "today",
            "ordering": "priority",
            "include_completed": True,
        }
    ).is_valid()
    assert MyTasksQuerySerializer(data={"page_size": 100}).is_valid()
    for bad_q in [
        {"page_size": 0},
        {"page_size": 101},
        {"due_bucket": "next_year"},
        {"ordering": "random"},
        {"search": ""},
        {"unknown": "x"},
    ]:
        assert not MyTasksQuerySerializer(data=bad_q).is_valid(), f"Expected invalid for {bad_q}"


@pytest.mark.case_id("TC_G15_10_002", "TC_G15_10_009")
def test_rank_for_position_covers_all_ordering_and_rebalance_branches():
    project = SimpleNamespace(pk=uuid4())
    actor = SimpleNamespace(id=uuid4())
    task = SimpleNamespace(pk=uuid4())
    state = SimpleNamespace(pk=uuid4())

    def _run(rows, prev_id=None, next_id=None):
        qs = MagicMock()
        qs.filter.return_value.exclude.return_value.order_by.return_value = rows
        with patch("apps.tasks.services.workflow.Task.objects.select_for_update", return_value=qs):
            return rank_for_position(project, actor, task, state, prev_id, next_id)

    # Empty column without neighbors -> 10000.0
    assert _run([], None, None) == 10000.0

    # Self-referencing neighbor -> 409 VERSION_CONFLICT
    with pytest.raises(CoreAPIError) as self_exc:
        _run([], task.pk, None)
    assert self_exc.value.status_code == 409

    row_a = SimpleNamespace(pk=uuid4(), sort_order=10000.0)
    row_b = SimpleNamespace(pk=uuid4(), sort_order=20000.0)
    row_c = SimpleNamespace(pk=uuid4(), sort_order=30000.0)

    # Non-empty column without neighbor -> 409 VERSION_CONFLICT
    with pytest.raises(CoreAPIError) as empty_nb_exc:
        _run([row_a], None, None)
    assert empty_nb_exc.value.status_code == 409

    # Neighbor not in target column -> 409 VERSION_CONFLICT
    with pytest.raises(CoreAPIError) as foreign_nb_exc:
        _run([row_a], uuid4(), None)
    assert foreign_nb_exc.value.status_code == 409

    # Non-adjacent neighbors (row_a .. row_c skipping row_b) -> 409 VERSION_CONFLICT
    with pytest.raises(CoreAPIError) as non_adj_exc:
        _run([row_a, row_b, row_c], row_a.pk, row_c.pk)
    assert non_adj_exc.value.status_code == 409

    # Valid insertions: top (hi - 10000), bottom (lo + 10000), middle ((lo + hi) / 2)
    assert _run([row_a, row_b], None, row_a.pk) == 0.0
    assert _run([row_a, row_b], row_b.pk, None) == 30000.0
    assert _run([row_a, row_b], row_a.pk, row_b.pk) == 15000.0

    # Exhausted float precision triggers rebalance via persist_task (task.reordered)
    tight_a = SimpleNamespace(pk=uuid4(), sort_order=1.0)
    tight_b = SimpleNamespace(pk=uuid4(), sort_order=1.0)
    qs_tight = MagicMock()
    qs_tight.filter.return_value.exclude.return_value.order_by.return_value = [tight_a, tight_b]

    def _rebalance(_project, _actor, row, updates, *, event_type):
        assert event_type == "task.reordered"
        row.sort_order = updates["sort_order"]

    with (
        patch("apps.tasks.services.workflow.Task.objects.select_for_update", return_value=qs_tight),
        patch("apps.tasks.services.workflow.persist_task", side_effect=_rebalance) as mock_persist,
    ):
        rebalanced = rank_for_position(project, actor, task, state, tight_a.pk, tight_b.pk)
    assert rebalanced == 15000.0
    assert mock_persist.call_count == 2


@pytest.mark.case_id("TC_G15_10_002", "TC_G15_10_005", "TC_G15_10_007", "TC_G15_10_010")
def test_transition_task_covers_invalid_state_and_completed_at_lifecycle():
    actor = SimpleNamespace(id=uuid4())
    project = SimpleNamespace(pk=uuid4(), board_revision=7)
    started_state = SimpleNamespace(pk=uuid4(), group="STARTED")
    completed_state = SimpleNamespace(pk=uuid4(), group="COMPLETED")
    existing_done = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    now = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)

    # Target state from another project -> 422 VALIDATION_ERROR
    task_open = SimpleNamespace(
        pk=uuid4(),
        version=1,
        state=started_state,
        state_id=started_state.pk,
        completed_at=None,
    )
    state_mgr = MagicMock()
    state_mgr.filter.return_value.first.return_value = None
    with (
        patch("apps.tasks.services.workflow.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.workflow.lock_task", return_value=(project, task_open)),
        patch(
            "apps.tasks.services.workflow.require_task_writer",
            return_value=SimpleNamespace(role="LEADER"),
        ),
        patch("apps.tasks.services.workflow.check_version"),
        patch(
            "apps.tasks.services.workflow.State.objects.select_for_update", return_value=state_mgr
        ),
        pytest.raises(CoreAPIError) as bad_state_exc,
    ):
        transition_task(actor, task_open.pk, {"expected_version": 1, "target_state_id": uuid4()})
    assert bad_state_exc.value.status_code == 422
    assert bad_state_exc.value.code == "VALIDATION_ERROR"

    # Case A: STARTED -> COMPLETED sets completed_at=now
    # Case B: COMPLETED -> COMPLETED preserves existing completed_at
    # Case C: COMPLETED -> STARTED resets completed_at=None
    for task_obj, target_state, expected_completed in [
        (task_open, completed_state, now),
        (
            SimpleNamespace(
                pk=uuid4(),
                version=2,
                state=completed_state,
                state_id=completed_state.pk,
                completed_at=existing_done,
            ),
            completed_state,
            existing_done,
        ),
        (
            SimpleNamespace(
                pk=uuid4(),
                version=2,
                state=completed_state,
                state_id=completed_state.pk,
                completed_at=existing_done,
            ),
            started_state,
            None,
        ),
    ]:
        state_mgr.filter.return_value.first.return_value = target_state
        with (
            patch(
                "apps.tasks.services.workflow.transaction.atomic", side_effect=lambda: nullcontext()
            ),
            patch("apps.tasks.services.workflow.lock_task", return_value=(project, task_obj)),
            patch(
                "apps.tasks.services.workflow.require_task_writer",
                return_value=SimpleNamespace(role="LEADER"),
            ),
            patch("apps.tasks.services.workflow.check_version"),
            patch(
                "apps.tasks.services.workflow.State.objects.select_for_update",
                return_value=state_mgr,
            ),
            patch("apps.tasks.services.workflow.rank_for_position", return_value=10000.0),
            patch("apps.tasks.services.workflow.timezone.now", return_value=now),
            patch("apps.tasks.services.workflow.persist_task") as mock_persist,
            patch("apps.tasks.services.workflow.task_queryset", return_value=MagicMock()),
            patch(
                "apps.tasks.services.workflow.serialize_tasks",
                return_value={"id": str(task_obj.pk)},
            ),
        ):
            resp = transition_task(
                actor,
                task_obj.pk,
                {"expected_version": task_obj.version, "target_state_id": target_state.pk},
            )
        assert resp.status_code == 200
        assert resp.data["data"]["board_revision"] == 7
        mock_persist.assert_called_once_with(
            project,
            actor,
            task_obj,
            {
                "state_id": target_state.pk,
                "sort_order": 10000.0,
                "completed_at": expected_completed,
            },
            event_type="task.transitioned",
        )


@pytest.mark.case_id("TC_G15_10_007", "TC_G15_10_011")
def test_project_progress_metrics_compute_completion_percent_and_points_accurately():
    today = date(2026, 12, 9)

    # Empty project -> completion_percent is None
    empty_qs = MagicMock()
    empty_qs.values.return_value.annotate.return_value.order_by.return_value = []
    totals_empty, dist_empty = metric_totals_and_groups(empty_qs, today)
    assert totals_empty["completion_percent"] is None
    assert dist_empty == []

    # 1 of 2 root work items completed (plus 1 completed subtask) -> 50.00%
    qs_half = MagicMock()
    qs_half.values.return_value.annotate.return_value.order_by.return_value = [
        {
            "state__group": "UNSTARTED",
            "task_count": 1,
            "work_item_count": 1,
            "blocked_task_count": 0,
            "overdue_task_count": 0,
            "estimated_count": 1,
            "unestimated_count": 0,
            "known_estimate_points": 5,
        },
        {
            "state__group": "COMPLETED",
            "task_count": 2,
            "work_item_count": 1,
            "blocked_task_count": 0,
            "overdue_task_count": 0,
            "estimated_count": 1,
            "unestimated_count": 0,
            "known_estimate_points": 5,
        },
        {
            "state__group": "CANCELLED",
            "task_count": 0,
            "work_item_count": 0,
            "blocked_task_count": 0,
            "overdue_task_count": 0,
            "estimated_count": 0,
            "unestimated_count": 0,
            "known_estimate_points": 0,
        },
    ]
    totals_half, dist_half = metric_totals_and_groups(qs_half, today)
    assert totals_half["work_item_count"] == 2
    assert totals_half["completed_work_item_count"] == 1
    assert totals_half["completed_estimate_points"] == 5
    assert totals_half["known_estimate_points"] == 10
    assert totals_half["completion_percent"] == Decimal("50.00")
    assert len(dist_half) == 3

    # metric_totals 2/3 rounds accurately to 66.67%
    qs_two_thirds = MagicMock()
    qs_two_thirds.aggregate.return_value = {
        "task_count": 3,
        "work_item_count": 3,
        "completed_task_count": 2,
        "completed_work_item_count": 2,
        "cancelled_task_count": 0,
        "cancelled_work_item_count": 0,
        "blocked_task_count": 0,
        "overdue_task_count": 0,
        "estimated_count": 3,
        "unestimated_count": 0,
        "known_estimate_points": 15,
        "completed_estimate_points": 10,
        "cancelled_estimate_points": 0,
    }
    res_two_thirds = metric_totals(qs_two_thirds, today)
    assert res_two_thirds["completion_percent"] == Decimal("66.67")
