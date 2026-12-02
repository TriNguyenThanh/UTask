"""Unit tests for US-02 AI backlog approval serializers, provenance, hashing, and apply."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from apps.tasks.serializers.ai import (
    ActionApplySerializer,
    ApprovedActionSerializer,
    BacklogApplySerializer,
    SubtaskApplySerializer,
)
from apps.tasks.services import ai_apply
from common.errors import CoreAPIError
from infrastructure.ai import VerifiedProposal

pytestmark = pytest.mark.unit


def _sample_item(*, local_id="t1", ai_revision="rev-1", title="Task 1", dependencies=None):
    return {
        "local_id": local_id,
        "ai_revision": ai_revision,
        "title": title,
        "description_html": "<p>Chi tiết</p>",
        "acceptance_criteria": "Đạt yêu cầu",
        "type": "TASK",
        "priority": "MEDIUM",
        "dependencies": dependencies if dependencies is not None else [],
    }


def _make_verified_proposal(
    *,
    project_id,
    actor_id,
    proposal_id="prop-1",
    kind="BACKLOG",
    context_version=1,
    item_revisions=None,
    parent_id=None,
    expires_at=None,
    target_task_ids=frozenset(),
):
    return VerifiedProposal(
        project_id=project_id,
        proposal_id=proposal_id,
        kind=kind,
        context_version=context_version,
        item_revisions=item_revisions or {"t1": "rev-1", "t2": "rev-1"},
        actor_ids=frozenset({actor_id}),
        expires_at=expires_at or (datetime.now(UTC) + timedelta(minutes=10)),
        parent_id=parent_id,
        target_task_ids=target_task_ids,
    )


@pytest.mark.case_id("TC_US02_012")
def test_ai_apply_serializers_validate_bounds_and_action_fields():
    ok = BacklogApplySerializer(
        data={
            "proposal_id": "prop-1",
            "context_version": 0,
            "expected_project_version": 1,
            "tasks": [_sample_item()],
        }
    )
    assert ok.is_valid(), ok.errors

    empty_tasks = BacklogApplySerializer(
        data={
            "proposal_id": "prop-1",
            "context_version": 0,
            "expected_project_version": 1,
            "tasks": [],
        }
    )
    assert not empty_tasks.is_valid()
    assert "ít nhất một công việc" in str(empty_tasks.errors)

    too_many = BacklogApplySerializer(
        data={
            "proposal_id": "prop-1",
            "context_version": 0,
            "expected_project_version": 1,
            "tasks": [_sample_item(local_id=f"t{i}") for i in range(101)],
        }
    )
    assert not too_many.is_valid()

    empty_subtasks = SubtaskApplySerializer(
        data={
            "proposal_id": "prop-1",
            "context_version": 0,
            "expected_parent_version": 1,
            "subtasks": [],
        }
    )
    assert not empty_subtasks.is_valid()

    valid_action = ApprovedActionSerializer(
        data={
            "kind": "SET_PRIORITY",
            "task_id": str(uuid4()),
            "expected_version": 1,
            "priority": "HIGH",
        }
    )
    assert valid_action.is_valid(), valid_action.errors

    invalid_action = ApprovedActionSerializer(
        data={
            "kind": "SET_PRIORITY",
            "task_id": str(uuid4()),
            "expected_version": 1,
            "due_date": "2026-12-31",
        }
    )
    assert not invalid_action.is_valid()

    valid_batch = ActionApplySerializer(
        data={
            "proposal_id": "prop-1",
            "item_id": "act-1",
            "ai_revision": "rev-1",
            "context_version": 1,
            "actions": [
                {
                    "kind": "SET_DEADLINE",
                    "task_id": str(uuid4()),
                    "expected_version": 1,
                    "due_date": None,
                }
            ],
        }
    )
    assert valid_batch.is_valid(), valid_batch.errors


@pytest.mark.case_id("TC_US02_009", "TC_US02_011")
def test_approved_item_hash_normalizes_lists_and_html():
    project_id = uuid4()
    u1, u2 = str(uuid4()), str(uuid4())
    item_a = {
        "local_id": "t1",
        "ai_revision": "rev-1",
        "title": "Xây dựng API",
        "description_html": "<p>Mô tả</p><script>alert(1)</script>",
        "assignee_ids": [u2, u1, u2],
        "label_ids": [],
        "dependencies": ["d2", "d1"],
    }
    item_b = {
        "local_id": "t1",
        "ai_revision": "rev-1",
        "title": "Xây dựng API",
        "description_html": "<p>Mô tả</p>",
        "assignee_ids": [u1, u2],
        "label_ids": [],
        "dependencies": ["d1", "d2"],
    }
    assert ai_apply.approved_item_hash(project_id, None, item_a) == ai_apply.approved_item_hash(
        project_id, None, item_b
    )
    assert ai_apply.approved_item_hash(project_id, None, item_a) != ai_apply.approved_item_hash(
        project_id, uuid4(), item_a
    )


@pytest.mark.case_id("TC_US02_013")
def test_verified_proposal_validate_rejects_expired_wrong_actor_revision_and_action():
    project_id = uuid4()
    actor = SimpleNamespace(id=uuid4())
    payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "tasks": [{"local_id": "t1", "ai_revision": "rev-1"}],
    }
    valid = _make_verified_proposal(project_id=project_id, actor_id=actor.id)
    assert valid.validate(actor, project_id, payload, "BACKLOG") is valid

    expired = _make_verified_proposal(
        project_id=project_id,
        actor_id=actor.id,
        expires_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    with pytest.raises(CoreAPIError) as exp_exc:
        expired.validate(actor, project_id, payload, "BACKLOG")
    assert exp_exc.value.code == "AI_PROVENANCE_INVALID"

    outsider = SimpleNamespace(id=uuid4())
    with pytest.raises(CoreAPIError):
        valid.validate(outsider, project_id, payload, "BACKLOG")

    bad_rev_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "tasks": [{"local_id": "t1", "ai_revision": "tampered"}],
    }
    with pytest.raises(CoreAPIError):
        valid.validate(actor, project_id, bad_rev_payload, "BACKLOG")

    allowed_tid = uuid4()
    action_prop = _make_verified_proposal(
        project_id=project_id,
        actor_id=actor.id,
        kind="ACTION",
        item_revisions={"act-1": "rev-1"},
        target_task_ids=frozenset({allowed_tid}),
    )
    with pytest.raises(CoreAPIError) as act_exc:
        action_prop.validate(
            actor,
            project_id,
            {
                "proposal_id": "prop-1",
                "item_id": "act-1",
                "ai_revision": "rev-1",
                "context_version": 1,
                "actions": [{"task_id": uuid4()}],
            },
            "ACTION",
        )
    assert act_exc.value.code == "AI_PROVENANCE_INVALID"


@pytest.mark.case_id("TC_US02_005", "TC_US02_008", "TC_US02_009", "TC_US02_010")
def test_apply_tasks_creates_backlog_with_dependencies_and_handles_replay():
    actor = SimpleNamespace(id=uuid4())
    project = MagicMock(pk=uuid4(), identifier="UTK", version=1, board_revision=0)
    payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_project_version": 1,
        "tasks": [
            _sample_item(local_id="t1", dependencies=[]),
            _sample_item(local_id="t2", dependencies=["t1"]),
        ],
    }
    proof = _make_verified_proposal(project_id=project.pk, actor_id=actor.id)
    scope = {"actor": str(actor.id), "key": "k-apply"}

    # Non-leader rejected by require_task_writer(leader_only=True) (TC_US02_008)
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch(
            "apps.tasks.services.ai_apply.require_task_writer",
            side_effect=CoreAPIError("LEADER_PERMISSION_REQUIRED", "Chỉ trưởng nhóm", 403),
        ),
        pytest.raises(CoreAPIError) as role_exc,
    ):
        ai_apply.apply_tasks(actor, project.pk, payload, scope, proof)
    assert role_exc.value.status_code == 403
    assert role_exc.value.code == "LEADER_PERMISSION_REQUIRED"

    # Replay short-circuit (TC_US02_010)
    receipt = SimpleNamespace(operation_id=uuid4())
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, False)),
        patch("apps.tasks.services.ai_apply.replay_response", return_value="replayed") as mock_rep,
        patch("apps.tasks.services.ai_apply.create_tasks_locked") as mock_create,
    ):
        assert ai_apply.apply_tasks(actor, project.pk, payload, scope, proof) == "replayed"
    mock_rep.assert_called_once_with(receipt)
    mock_create.assert_not_called()

    # Happy path creates 2 tasks + 1 BLOCKS relation + emits work.ai_proposal.applied
    created_ids: list = []

    def fake_create_locked(_proj, _act, _items, *, source, task_ids):
        assert source == "AI_BACKLOG"
        created_ids.extend(task_ids)
        return []

    def fake_bulk_create_rels(rels):
        return [
            SimpleNamespace(
                pk=uuid4(),
                task_id=r.task_id,
                related_task_id=r.related_task_id,
                relation_type=r.relation_type,
            )
            for r in rels
        ]

    def fake_in_bulk(ids_arg):
        return {
            tid: SimpleNamespace(
                pk=tid,
                project=project,
                sequence_id=idx + 1,
                version=1,
                updated_at=None,
            )
            for idx, tid in enumerate(ids_arg)
        }

    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        patch("apps.tasks.services.ai_apply.Task.objects") as mock_task_mgr,
        patch("apps.tasks.services.ai_apply.create_tasks_locked", side_effect=fake_create_locked),
        patch("apps.tasks.services.ai_apply.check_cycles"),
        patch("apps.tasks.services.ai_apply.TaskRelation.objects") as mock_rel_mgr,
        patch("apps.tasks.services.ai_apply.relation_data", return_value={"relation": "ok"}),
        patch("apps.tasks.services.ai_apply.record_activities") as mock_rec,
        patch("apps.tasks.services.ai_apply.emit_events") as mock_emits,
        patch("apps.tasks.services.ai_apply.emit_event") as mock_emit,
        patch("apps.tasks.services.ai_apply.AIProposalAppliedEventSerializer") as mock_ev_ser,
        patch(
            "apps.tasks.services.ai_apply.save_receipt",
            side_effect=lambda _s, _p, data, status, message: (status, data, message),
        ),
    ):
        mock_task_mgr.filter.return_value = []
        mock_task_mgr.filter.return_value = []
        # Second .filter() is for live dependency ids; configure side_effect cleanly
        dep_qs = MagicMock()
        dep_qs.values_list.side_effect = lambda *_a, **_k: set(created_ids)
        mock_task_mgr.filter.side_effect = [[], dep_qs]
        mock_task_mgr.in_bulk.side_effect = fake_in_bulk
        mock_task_mgr.select_related.return_value.in_bulk.side_effect = fake_in_bulk
        mock_rel_mgr.bulk_create.side_effect = fake_bulk_create_rels
        mock_ev_ser.return_value.data = {"event": "applied"}

        status, data, _msg = ai_apply.apply_tasks(actor, project.pk, payload, scope, proof)

    assert status == 201
    assert data["source"] == "AI_BACKLOG"
    assert data["created_count"] == 2
    assert len(data["affected_tasks"]) == 2
    mock_rec.assert_called_once()
    mock_emits.assert_called_once()
    mock_emit.assert_called_once()


@pytest.mark.case_id("TC_US02_006", "TC_US02_011", "TC_US02_012", "TC_US02_013")
def test_apply_tasks_rejects_duplicates_conflicts_cycles_and_stale_versions():
    actor = SimpleNamespace(id=uuid4())
    project = MagicMock(pk=uuid4(), identifier="UTK", version=2)
    scope = {"actor": str(actor.id), "key": "k-err"}
    receipt = SimpleNamespace(operation_id=uuid4())

    # Duplicate local_id
    dup_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_project_version": 2,
        "tasks": [_sample_item(local_id="t1"), _sample_item(local_id="t1")],
    }
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        pytest.raises(CoreAPIError) as dup_exc,
    ):
        ai_apply.apply_tasks(actor, project.pk, dup_payload, scope, None)
    assert dup_exc.value.code == "VALIDATION_ERROR"

    # Existing item payload conflict (TC_US02_011)
    item = _sample_item(local_id="t1", title="Modified Title")
    existing_row = SimpleNamespace(
        pk=uuid4(), ai_local_id="t1", ai_payload_hash="old-hash", parent_id=None
    )
    conflict_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_project_version": 2,
        "tasks": [item],
    }
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        patch("apps.tasks.services.ai_apply.Task.objects.filter", return_value=[existing_row]),
        pytest.raises(CoreAPIError) as conf_exc,
    ):
        ai_apply.apply_tasks(actor, project.pk, conflict_payload, scope, None)
    assert conf_exc.value.code == "AI_ITEM_PAYLOAD_CONFLICT"
    assert conf_exc.value.status_code == 422

    # Self-dependency rejected
    self_dep_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_project_version": 2,
        "tasks": [_sample_item(local_id="t1", dependencies=["t1"])],
    }
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        patch("apps.tasks.services.ai_apply.Task.objects.filter", return_value=[]),
        pytest.raises(CoreAPIError) as dep_exc,
    ):
        ai_apply.apply_tasks(actor, project.pk, self_dep_payload, scope, None)
    assert dep_exc.value.code == "VALIDATION_ERROR"

    # Missing VerifiedProposal -> 422 AI_PROVENANCE_INVALID (TC_US02_013)
    valid_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_project_version": 2,
        "tasks": [_sample_item(local_id="t1")],
    }
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        patch("apps.tasks.services.ai_apply.Task.objects.filter", return_value=[]),
        pytest.raises(CoreAPIError) as prov_exc,
    ):
        ai_apply.apply_tasks(actor, project.pk, valid_payload, scope, proof=object())
    assert prov_exc.value.code == "AI_PROVENANCE_INVALID"
    assert prov_exc.value.status_code == 422

    # Stale project version -> 409 VERSION_CONFLICT (TC_US02_006)
    stale_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_project_version": 1,
        "tasks": [_sample_item(local_id="t1")],
    }
    proof = _make_verified_proposal(project_id=project.pk, actor_id=actor.id)
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        patch("apps.tasks.services.ai_apply.Task.objects.filter", return_value=[]),
        pytest.raises(CoreAPIError) as ver_exc,
    ):
        ai_apply.apply_tasks(actor, project.pk, stale_payload, scope, proof)
    assert ver_exc.value.code == "VERSION_CONFLICT"
    assert ver_exc.value.status_code == 409

    # Existing item with identical hash skips re-creation (created_count=0)
    clean_item = _sample_item(local_id="t1", title="Same")
    clean_item["description_html"] = "Plain text"
    same_hash = ai_apply.approved_item_hash(project.pk, None, clean_item)
    existing_same = SimpleNamespace(
        pk=uuid4(), ai_local_id="t1", ai_payload_hash=same_hash, parent_id=None
    )
    same_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_project_version": 2,
        "tasks": [clean_item],
    }
    task_row = SimpleNamespace(pk=existing_same.pk, project=project, sequence_id=9, version=1)
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_project", return_value=project),
        patch("apps.tasks.services.ai_apply.require_task_writer"),
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        patch("apps.tasks.services.ai_apply.Task.objects") as mock_task_mgr,
        patch(
            "apps.tasks.services.ai_apply.save_receipt",
            side_effect=lambda _s, _p, data, status, message: (status, data, message),
        ),
    ):
        mock_task_mgr.filter.return_value = [existing_same]
        mock_task_mgr.select_related.return_value.in_bulk.return_value = {
            existing_same.pk: task_row
        }
        status, data, _msg = ai_apply.apply_tasks(actor, project.pk, same_payload, scope, proof)
    assert status == 201
    assert data["created_count"] == 0

    # Subtask path: parent from different project raises INVALID_OPERATION
    other_project = MagicMock(pk=uuid4(), identifier="OTH", version=1)
    parent = SimpleNamespace(pk=uuid4(), version=1)
    sub_payload = {
        "proposal_id": "prop-1",
        "context_version": 1,
        "expected_parent_version": 1,
        "subtasks": [_sample_item(local_id="s1")],
    }
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_task", return_value=(other_project, parent)),
        pytest.raises(CoreAPIError) as parent_exc,
    ):
        ai_apply.apply_tasks(actor, project.pk, sub_payload, scope, proof, parent_id=parent.pk)
    assert parent_exc.value.code == "INVALID_OPERATION"

    # Subtask path: valid parent checks member fields & check_version and creates AI_DECOMPOSED
    sub_proof = _make_verified_proposal(
        project_id=project.pk,
        actor_id=actor.id,
        kind="SUBTASK",
        parent_id=parent.pk,
        item_revisions={"s1": "rev-1"},
    )
    sub_id = uuid4()
    sub_task_row = SimpleNamespace(pk=sub_id, project=project, sequence_id=10, version=1)
    with (
        patch("apps.tasks.services.ai_apply.transaction.atomic", side_effect=lambda: nullcontext()),
        patch("apps.tasks.services.ai_apply.lock_task", return_value=(project, parent)),
        patch(
            "apps.tasks.services.ai_apply.require_task_writer",
            return_value=SimpleNamespace(role="MEMBER"),
        ),
        patch("apps.tasks.services.ai_apply.require_member_fields") as mock_fields,
        patch("apps.tasks.services.ai_apply.claim_receipt", return_value=(receipt, True)),
        patch("apps.tasks.services.ai_apply.Task.objects") as mock_task_mgr,
        patch(
            "apps.tasks.services.ai_apply.subtask_payload", side_effect=lambda _p, _a, _pa, _m, v: v
        ),
        patch("apps.tasks.services.ai_apply.create_tasks_locked") as mock_create,
        patch("apps.tasks.services.ai_apply.emit_event"),
        patch("apps.tasks.services.ai_apply.AIProposalAppliedEventSerializer") as mock_ev_ser,
        patch(
            "apps.tasks.services.ai_apply.save_receipt",
            side_effect=lambda _s, _p, data, status, message: (status, data, message),
        ),
    ):
        mock_task_mgr.filter.return_value = []
        mock_task_mgr.select_related.return_value.in_bulk.return_value = {sub_id: sub_task_row}
        mock_create.side_effect = lambda *_a, task_ids, **_k: (
            mock_task_mgr.select_related.return_value.in_bulk.__setattr__(
                "return_value", {task_ids[0]: sub_task_row}
            )
            or []
        )
        mock_ev_ser.return_value.data = {"event": "applied"}
        status, data, _msg = ai_apply.apply_tasks(
            actor, project.pk, sub_payload, scope, sub_proof, parent_id=parent.pk
        )
    assert status == 201
    assert data["source"] == "AI_DECOMPOSED"
    mock_fields.assert_called_once()
