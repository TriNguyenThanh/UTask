"""Unit tests for durable GitHub connection operation state machine and recovery.

Nguồn yêu cầu: tests/user_story.md (US3-03) và tests/utask_test_cases.xlsx.
Phạm vi: apps/integrations/services/operations.py.
"""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from django.test import override_settings

from apps.integrations.services import operations
from apps.messaging.models import IdempotencyStatus
from common.errors import CoreAPIError
from infrastructure.integration import ConnectionFact

pytestmark = pytest.mark.unit

_ATOMIC_PATCH = "apps.integrations.services.operations.transaction.atomic"
_LOCK_PROJECT_PATCH = "apps.integrations.services.operations.lock_project"
_OP_OBJECTS_PATCH = "apps.integrations.services.operations.GitHubConnectionOperation.objects"
_INTEGRATION_CLIENT_PATCH = "apps.integrations.services.operations.integration_client"
_REQUIRE_LEADER_PATCH = "apps.integrations.services.operations.require_leader"
_LOOKUP_RECEIPT_PATCH = "apps.integrations.services.operations.lookup_receipt"
_SAVE_RECEIPT_PATCH = "apps.integrations.services.operations.save_receipt"
_COMMAND_GEN_PATCH = "apps.integrations.services.operations.command_generation"
_SCHEDULE_FAIL_PATCH = "apps.integrations.services.operations.schedule_failure"
_FINISH_STATUS_PATCH = "apps.integrations.services.operations.finish_status"
_SCOPE_CONNECT = "work.github.connect"
_REPO_ID = "123456"
_OP_ID = "op-recover-1"
_OWNER = "utask-org"
_REPO_NAME = "utask-repo"
_CODE_OP_CONFLICT = "OPERATION_CONFLICT"
_KEY_PROJECT_ID = "project_id"
_KEY_OPERATION_ID = "operation_id"
_KEY_GENERATION = "generation"
_KEY_EXPECTED_GEN = "expected_generation"
_KEY_GITHUB_REPO_ID = "github_repo_id"


def _prepared_dict(
    project_id, *, generation=1, source_version=1, status="PENDING", repo_id=_REPO_ID
):
    return {
        _KEY_PROJECT_ID: str(project_id),
        _KEY_OPERATION_ID: _OP_ID,
        _KEY_GENERATION: generation,
        "source_version": source_version,
        "status": status,
        "repo_id": repo_id,
        "repo_owner": _OWNER,
        "repo_name": _REPO_NAME,
        "default_branch": "main",
        "synced_at": "2026-12-09T10:00:00+00:00",
    }


def _fact(project_id, *, generation=1, source_version=2, status="CONNECTED", repo_id=_REPO_ID):
    return ConnectionFact(
        project_id=project_id,
        operation_id=_OP_ID,
        generation=generation,
        source_version=source_version,
        status=status,
        repo_id=repo_id,
        repo_owner=_OWNER,
        repo_name=_REPO_NAME,
        default_branch="main",
        synced_at=datetime(2026, 12, 9, 10, 5, tzinfo=UTC),
    )


def _op_row(project_id, **overrides):
    defaults = {
        "pk": uuid4(),
        "project_id": project_id,
        "project": SimpleNamespace(pk=project_id, github_connection_generation=0),
        "operation_id": _OP_ID,
        "actor_user_id": uuid4(),
        "action": "CONNECT",
        "state": "NEW",
        "generation": None,
        "payload_hash": "hash-1",
        "request_body": {
            _KEY_OPERATION_ID: _OP_ID,
            "action": "CONNECT",
            _KEY_EXPECTED_GEN: 0,
            _KEY_GITHUB_REPO_ID: _REPO_ID,
        },
        "prepared": _prepared_dict(project_id),
        "response_data": {"status": "PENDING", _KEY_OPERATION_ID: _OP_ID},
        "result": None,
        "accepted_at": None,
        "attempts": 0,
        "next_attempt_at": datetime(2026, 12, 9, 9, 0, tzinfo=UTC),
        "last_error": "",
        "save": MagicMock(),
        "refresh_from_db": MagicMock(),
        "delete": MagicMock(),
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _status_payload(project_id, *, state="PREPARED", generation=1, result=None):
    return {
        _KEY_PROJECT_ID: str(project_id),
        _KEY_OPERATION_ID: _OP_ID,
        "action": "CONNECT",
        _KEY_GENERATION: generation,
        "state": state,
        "result": result
        if result is not None
        else _prepared_dict(project_id, generation=generation),
    }


@pytest.mark.case_id("TC_US3_03_006")
def test_validate_operation_status_rejects_binding_mismatches():
    project_id = uuid4()
    row = _op_row(project_id, generation=1)
    good = _status_payload(project_id, generation=1)
    operations.validate_operation_status(row, good)

    for bad_patch in (
        {_KEY_PROJECT_ID: str(uuid4())},
        {_KEY_OPERATION_ID: "other-op"},
        {"action": "DISCONNECT"},
        {_KEY_GENERATION: 2},
    ):
        bad = {**good, **bad_patch}
        with pytest.raises(CoreAPIError) as exc_info:
            operations.validate_operation_status(row, bad)
        assert exc_info.value.status_code == 503


@pytest.mark.case_id("TC_US3_03_006")
def test_apply_final_locked_validates_state_version_and_repo_binding():
    project_id = uuid4()
    project = SimpleNamespace(pk=project_id)

    # Terminal row state rejected
    aborted_row = _op_row(project_id, state="ABORT", generation=1, accepted_at=datetime.now(UTC))
    with pytest.raises(CoreAPIError) as aborted_exc:
        operations.apply_final_locked(project, aborted_row, _fact(project_id))
    assert aborted_exc.value.status_code == 503

    # Unaccepted row -> 409 SOURCE_VERSION_CONFLICT
    unaccepted_row = _op_row(project_id, state="CONFIRM", generation=1, accepted_at=None)
    with pytest.raises(CoreAPIError) as unaccepted_exc:
        operations.apply_final_locked(project, unaccepted_row, _fact(project_id))
    assert unaccepted_exc.value.status_code == 409

    # Final source_version <= prepared source_version -> 503
    confirm_row = _op_row(project_id, state="CONFIRM", generation=1, accepted_at=datetime.now(UTC))
    with pytest.raises(CoreAPIError) as stale_ver_exc:
        operations.apply_final_locked(project, confirm_row, _fact(project_id, source_version=1))
    assert stale_ver_exc.value.status_code == 503

    # CONNECTED repo mismatch -> 503
    with pytest.raises(CoreAPIError) as repo_mismatch_exc:
        operations.apply_final_locked(project, confirm_row, _fact(project_id, repo_id="999999"))
    assert repo_mismatch_exc.value.status_code == 503

    # Valid confirmation updates state and result
    valid_fact = _fact(project_id, source_version=2)
    with patch(
        "apps.integrations.services.repositories.apply_connection_locked", return_value=True
    ) as mock_apply:
        changed = operations.apply_final_locked(project, confirm_row, valid_fact)
    assert changed is True
    assert confirm_row.state == "CONFIRMED"
    assert confirm_row.result["source_version"] == 2
    assert confirm_row.last_error == ""
    mock_apply.assert_called_once_with(project, valid_fact, None)


@pytest.mark.case_id("TC_US3_03_006")
def test_schedule_failure_skips_terminal_and_logs_when_exhausted():
    project_id = uuid4()
    confirmed = _op_row(project_id, state="CONFIRMED")
    exhausted = _op_row(project_id, state="CONFIRM", generation=1, attempts=9)

    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
    ):
        mock_mgr.get.return_value = confirmed
        mock_mgr.select_for_update.return_value.get.return_value = confirmed
        operations.schedule_failure(confirmed.pk, RuntimeError("boom"))
        confirmed.save.assert_not_called()

        mock_mgr.get.return_value = exhausted
        mock_mgr.select_for_update.return_value.get.return_value = exhausted
        with patch.object(operations.logger, "warning") as mock_warn:
            operations.schedule_failure(exhausted.pk, RuntimeError("boom"))

    assert exhausted.attempts == 10
    assert exhausted.last_error == "RuntimeError"
    exhausted.save.assert_called_once()
    mock_warn.assert_called_once()


@pytest.mark.case_id("TC_US3_03_006")
def test_finish_status_covers_retired_confirmed_aborted_and_prepared_paths():
    project_id = uuid4()
    project = SimpleNamespace(pk=project_id)

    def _run(row, status):
        with (
            patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
            patch(_LOCK_PROJECT_PATCH, return_value=project),
            patch(_OP_OBJECTS_PATCH) as mock_mgr,
            patch(
                "apps.integrations.services.operations.apply_final_locked", return_value=True
            ) as mock_final,
        ):
            mock_mgr.get.return_value = row
            mock_mgr.select_for_update.return_value.get.return_value = row
            return operations.finish_status(row.pk, status), mock_final

    # Retired MISSING_PREPARE ignores late PREPARED
    retired = _op_row(project_id, state="FAILED", last_error=operations.MISSING_PREPARE)
    result, _ = _run(retired, _status_payload(project_id, state="PREPARED"))
    assert result is False

    # CONFIRMED delegates to apply_final_locked
    confirming = _op_row(project_id, state="CONFIRM", generation=1, accepted_at=datetime.now(UTC))
    confirmed_status = _status_payload(
        project_id,
        state="CONFIRMED",
        result=_prepared_dict(project_id, source_version=2, status="CONNECTED"),
    )
    res_conf, mock_final = _run(confirming, confirmed_status)
    assert res_conf is True
    mock_final.assert_called_once()

    # ABORTED conflicts if row already CONFIRMED
    already_confirmed = _op_row(project_id, state="CONFIRMED", generation=1)
    with pytest.raises(CoreAPIError) as conflict_exc:
        _run(already_confirmed, _status_payload(project_id, state="ABORTED"))
    assert conflict_exc.value.status_code == 503

    # ABORTED updates pending row
    pending_abort = _op_row(project_id, state="ABORT", generation=1)
    res_aborted, _ = _run(pending_abort, _status_payload(project_id, state="ABORTED"))
    assert res_aborted is False
    assert pending_abort.state == "ABORTED"

    # PREPARED with mismatched repo rejected
    new_row = _op_row(project_id, state="NEW")
    bad_prepared = _status_payload(
        project_id, state="PREPARED", result=_prepared_dict(project_id, repo_id="other")
    )
    with pytest.raises(CoreAPIError) as mismatch_exc:
        _run(new_row, bad_prepared)
    assert mismatch_exc.value.status_code == 503

    # PREPARED when accepted_at set and prepared changed -> 503
    accepted_row = _op_row(
        project_id,
        state="CONFIRM",
        generation=1,
        accepted_at=datetime.now(UTC),
        prepared=_prepared_dict(project_id, source_version=9),
    )
    with pytest.raises(CoreAPIError) as changed_exc:
        _run(accepted_row, _status_payload(project_id, state="PREPARED"))
    assert changed_exc.value.status_code == 503

    # PREPARED on unaccepted NEW row transitions to ABORT
    crash_row = _op_row(project_id, state="NEW", accepted_at=None)
    res_crash, _ = _run(crash_row, _status_payload(project_id, state="PREPARED"))
    assert res_crash is False
    assert crash_row.state == "ABORT"


@pytest.mark.case_id("TC_US3_03_006")
def test_retire_missing_prepare_guards_and_transitions_due_new_row():
    project_id = uuid4()
    not_due = _op_row(
        project_id,
        state="NEW",
        next_attempt_at=datetime.now(UTC) + timedelta(seconds=60),
    )
    due = _op_row(
        project_id,
        state="NEW",
        next_attempt_at=datetime.now(UTC) - timedelta(seconds=10),
    )

    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
    ):
        mock_mgr.get.return_value = not_due
        mock_mgr.select_for_update.return_value.get.return_value = not_due
        assert operations.retire_missing_prepare(not_due.pk) is False

        mock_mgr.get.return_value = due
        mock_mgr.select_for_update.return_value.get.return_value = due
        assert operations.retire_missing_prepare(due.pk) is True

    assert due.state == "FAILED"
    assert due.last_error == operations.MISSING_PREPARE
    due.save.assert_called_once()


@pytest.mark.case_id("TC_US3_03_006")
def test_recover_missing_prepare_handles_fenced_late_abort_and_error_paths():
    project_id = uuid4()
    row = _op_row(project_id, state="FAILED", last_error=operations.MISSING_PREPARE)
    client = MagicMock()

    # Path 1: fenced by a newer generation
    with (
        patch(_COMMAND_GEN_PATCH, return_value=2),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
    ):
        assert operations.recover_missing_prepare(row, client) is True
        mock_mgr.filter.return_value.update.assert_called_once_with(last_error="")

    # Path 2: late PREPARED reservation is aborted and finished
    client.status.return_value = _status_payload(project_id, state="PREPARED")
    client.abort.return_value = _status_payload(project_id, state="ABORTED")
    with (
        patch(_COMMAND_GEN_PATCH, return_value=0),
        patch(_FINISH_STATUS_PATCH) as mock_finish,
    ):
        assert operations.recover_missing_prepare(row, client) is True
        client.abort.assert_called_once_with(
            project_id=project_id, operation_id=_OP_ID, generation=1
        )
        mock_finish.assert_called_once()

    # Path 3: mismatched retired reservation triggers CoreAPIError -> deferred & returns False
    client.status.return_value = _status_payload(
        project_id, state="PREPARED", result=_prepared_dict(project_id, repo_id="wrong")
    )
    with (
        patch(_COMMAND_GEN_PATCH, return_value=0),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
    ):
        assert operations.recover_missing_prepare(row, client) is False
        mock_mgr.filter.return_value.update.assert_called_once()

    # Path 4: non-closed state returned from status -> deferred & returns False
    client.status.return_value = _status_payload(project_id, state="CONFIRMED")
    with (
        patch(_COMMAND_GEN_PATCH, return_value=0),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
    ):
        assert operations.recover_missing_prepare(row, client) is False
        mock_mgr.filter.return_value.update.assert_called_once()


@pytest.mark.case_id("TC_US3_03_006")
def test_recover_operation_dispatches_retired_terminal_abort_404_and_failure():
    project_id = uuid4()

    # 1. Retired MISSING_PREPARE dispatches to recover_missing_prepare
    retired = _op_row(project_id, state="FAILED", last_error=operations.MISSING_PREPARE)
    with (
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_INTEGRATION_CLIENT_PATCH, return_value=MagicMock()),
        patch(
            "apps.integrations.services.operations.recover_missing_prepare", return_value=True
        ) as mock_rec,
    ):
        mock_mgr.get.return_value = retired
        assert operations.recover_operation(retired.pk) is True
        mock_rec.assert_called_once()

    # 2. Terminal non-pending returns False
    done = _op_row(project_id, state="CONFIRMED")
    with patch(_OP_OBJECTS_PATCH) as mock_mgr:
        mock_mgr.get.return_value = done
        assert operations.recover_operation(done.pk) is False

    # 3. ABORT state calls client.abort + finish_status
    abort_row = _op_row(project_id, state="ABORT", generation=1)
    client = MagicMock()
    client.status.return_value = _status_payload(project_id, state="PREPARED")
    client.abort.return_value = _status_payload(project_id, state="ABORTED")
    with (
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_INTEGRATION_CLIENT_PATCH, return_value=client),
        patch(_FINISH_STATUS_PATCH) as mock_finish,
    ):
        mock_mgr.get.return_value = abort_row
        assert operations.recover_operation(abort_row.pk) is True
        client.abort.assert_called_once()
        assert mock_finish.call_count == 2

    # 4. 404 from status retires missing prepare -> True
    missing_row = _op_row(project_id, state="NEW")
    client_404 = MagicMock()
    client_404.status.side_effect = CoreAPIError("NOT_FOUND", "Not found", 404)
    with (
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_INTEGRATION_CLIENT_PATCH, return_value=client_404),
        patch("apps.integrations.services.operations.retire_missing_prepare", return_value=True),
    ):
        mock_mgr.get.return_value = missing_row
        assert operations.recover_operation(missing_row.pk) is True

    # 5. 503 error schedules failure -> False
    client_503 = MagicMock()
    client_503.status.side_effect = CoreAPIError("INTEGRATION_UNAVAILABLE", "Down", 503)
    with (
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_INTEGRATION_CLIENT_PATCH, return_value=client_503),
        patch(_SCHEDULE_FAIL_PATCH) as mock_sched,
    ):
        mock_mgr.get.return_value = missing_row
        assert operations.recover_operation(missing_row.pk) is False
        mock_sched.assert_called_once()


@pytest.mark.case_id("TC_US3_03_001", "TC_US3_03_006")
@override_settings(WORK_GITHUB_CONNECTION_ENABLED=True)
def test_start_operation_receipt_conflict_and_resume_branches():
    actor = SimpleNamespace(id=uuid4())
    project_id = uuid4()
    project = SimpleNamespace(pk=project_id, github_connection_generation=0)
    payload = {
        _KEY_GITHUB_REPO_ID: _REPO_ID,
        _KEY_OPERATION_ID: _OP_ID,
        "expected_connection_generation": 0,
    }
    expected_digest = operations.payload_hash(
        {
            _KEY_OPERATION_ID: _OP_ID,
            "action": "CONNECT",
            _KEY_EXPECTED_GEN: 0,
            _KEY_GITHUB_REPO_ID: _REPO_ID,
            "actor": str(actor.id),
        }
    )

    # 1. Incomplete receipt -> 409 CONCURRENT_MUTATION_IN_PROGRESS
    pending_receipt = SimpleNamespace(status=IdempotencyStatus.PREPARED, response_body=None)
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=pending_receipt),
        pytest.raises(CoreAPIError) as conc_exc,
    ):
        operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
    assert conc_exc.value.status_code == 409
    assert conc_exc.value.code == "CONCURRENT_MUTATION_IN_PROGRESS"

    # 2. Completed receipt -> replay_response
    done_receipt = SimpleNamespace(status=IdempotencyStatus.COMPLETED, response_body={"ok": True})
    replayed = MagicMock()
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=done_receipt),
        patch("apps.integrations.services.operations.replay_response", return_value=replayed),
    ):
        assert (
            operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
            is replayed
        )

    # 3. Existing row with mismatched payload_hash -> 409 OPERATION_CONFLICT
    bad_hash_row = _op_row(project_id, actor_user_id=actor.id, payload_hash="other-hash")
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=None),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        pytest.raises(CoreAPIError) as hash_exc,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = (
            bad_hash_row
        )
        operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
    assert hash_exc.value.code == _CODE_OP_CONFLICT

    # 4. Existing row already accepted -> save_receipt(202)
    accepted_row = _op_row(
        project_id,
        actor_user_id=actor.id,
        payload_hash=expected_digest,
        accepted_at=datetime.now(UTC),
    )
    saved_202 = MagicMock()
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=None),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_SAVE_RECEIPT_PATCH, return_value=saved_202) as mock_save,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = (
            accepted_row
        )
        res = operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
    assert res is saved_202
    assert mock_save.call_args.kwargs["status"] == 202

    # 5. Existing row in ABORT state -> 409 OPERATION_CONFLICT
    non_new_row = _op_row(
        project_id, actor_user_id=actor.id, payload_hash=expected_digest, state="ABORT"
    )
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=None),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        pytest.raises(CoreAPIError) as non_new_exc,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = non_new_row
        operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
    assert non_new_exc.value.code == _CODE_OP_CONFLICT


@pytest.mark.case_id("TC_US3_03_006")
@override_settings(WORK_GITHUB_CONNECTION_ENABLED=True)
def test_start_operation_resume_status_prepare_mismatch_and_cursor_abort():
    actor = SimpleNamespace(id=uuid4())
    project_id = uuid4()
    project = SimpleNamespace(pk=project_id, github_connection_generation=0)
    payload = {
        _KEY_GITHUB_REPO_ID: _REPO_ID,
        _KEY_OPERATION_ID: _OP_ID,
        "expected_connection_generation": 0,
    }
    expected_digest = operations.payload_hash(
        {
            _KEY_OPERATION_ID: _OP_ID,
            "action": "CONNECT",
            _KEY_EXPECTED_GEN: 0,
            _KEY_GITHUB_REPO_ID: _REPO_ID,
            "actor": str(actor.id),
        }
    )

    # Resume NEW row: status returns 404 -> prepare returns mismatched fact -> 503 source_error
    resumed_row = _op_row(
        project_id, actor_user_id=actor.id, payload_hash=expected_digest, state="NEW"
    )
    client_mismatch = MagicMock()
    client_mismatch.status.side_effect = CoreAPIError("NOT_FOUND", "missing", 404)
    client_mismatch.prepare.return_value = _fact(
        project_id, generation=1, source_version=1, status="PENDING", repo_id="wrong-repo"
    )
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=None),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_INTEGRATION_CLIENT_PATCH, return_value=client_mismatch),
        patch(_SCHEDULE_FAIL_PATCH) as mock_sched,
        pytest.raises(CoreAPIError) as mismatch_exc,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = resumed_row
        operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
    assert mismatch_exc.value.status_code == 503
    mock_sched.assert_called_once()

    # Resume NEW row: status returns non-PREPARED (ABORTED) -> finish_status & 409
    client_terminal = MagicMock()
    client_terminal.status.return_value = _status_payload(project_id, state="ABORTED")
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=None),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_INTEGRATION_CLIENT_PATCH, return_value=client_terminal),
        patch(_FINISH_STATUS_PATCH) as mock_finish,
        patch(_SCHEDULE_FAIL_PATCH),
        pytest.raises(CoreAPIError) as term_exc,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = resumed_row
        operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
    assert term_exc.value.code == _CODE_OP_CONFLICT
    mock_finish.assert_called_once()

    # Resume NEW row: status PREPARED -> second atomic cursor moved -> marks ABORT & raises 409
    row_phase2 = _op_row(
        project_id, actor_user_id=actor.id, payload_hash=expected_digest, state="NEW"
    )
    client_ok = MagicMock()
    client_ok.status.return_value = _status_payload(project_id, state="PREPARED")
    with (
        patch(_ATOMIC_PATCH, side_effect=lambda: nullcontext()),
        patch(_LOCK_PROJECT_PATCH, return_value=project),
        patch(_REQUIRE_LEADER_PATCH),
        patch(_LOOKUP_RECEIPT_PATCH, return_value=None),
        patch(_OP_OBJECTS_PATCH) as mock_mgr,
        patch(_INTEGRATION_CLIENT_PATCH, return_value=client_ok),
        patch(_COMMAND_GEN_PATCH, return_value=1),
        patch("apps.integrations.services.operations.queue_recovery") as mock_queue,
        pytest.raises(CoreAPIError) as ver_exc,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = row_phase2
        mock_mgr.select_for_update.return_value.get.return_value = row_phase2
        operations.start_operation(actor, project_id, payload, _SCOPE_CONNECT, "tok")
    assert ver_exc.value.status_code == 409
    assert ver_exc.value.code == "VERSION_CONFLICT"
    assert row_phase2.state == "ABORT"
    mock_queue.assert_called_once_with(row_phase2.pk)
