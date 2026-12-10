"""Unit tests for US3-03 repository connection rules, reconciliation, and guard.

Nguồn yêu cầu: tests/user_story.md (US3-03) và tests/utask_test_cases.xlsx.
Phạm vi: apps/integrations/serializers/repositories.py,
apps/integrations/services/repositories.py,
apps/integrations/services/operations.py::start_operation.
"""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.test import override_settings

from apps.integrations.serializers.repositories import (
    DisconnectRepositorySerializer,
    RepositoryInputSerializer,
)
from apps.integrations.services.operations import start_operation
from apps.integrations.services.repositories import (
    apply_connection_locked,
    reconcile_connection,
    repository_data,
)
from common.errors import CoreAPIError
from infrastructure.integration import ConnectionFact

pytestmark = pytest.mark.unit


def _connect_payload(**overrides):
    payload = {
        "github_repo_id": "123456",
        "operation_id": "op-connect-1",
        "expected_connection_generation": 0,
    }
    payload.update(overrides)
    return payload


@pytest.mark.case_id("TC_US3_03_001", "TC_US3_03_004")
@pytest.mark.parametrize(
    "payload",
    [
        _connect_payload(github_repo_id="1"),
        _connect_payload(github_repo_id="9" * 100),
        _connect_payload(operation_id="o"),
        _connect_payload(operation_id="A" * 100),
        _connect_payload(operation_id="op.connect:1_v-2"),
        _connect_payload(expected_connection_generation=0),
        _connect_payload(expected_connection_generation=9223372036854775806),
    ],
)
def test_repository_input_accepts_valid_boundaries(payload):
    serializer = RepositoryInputSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors


@pytest.mark.case_id("TC_US3_03_004")
@pytest.mark.parametrize(
    "payload",
    [
        _connect_payload(github_repo_id="0"),
        _connect_payload(github_repo_id="0123"),
        _connect_payload(github_repo_id=""),
        _connect_payload(github_repo_id="12a"),
        _connect_payload(github_repo_id="1" * 101),
        _connect_payload(operation_id="."),
        _connect_payload(operation_id=".."),
        _connect_payload(operation_id=""),
        _connect_payload(operation_id="a" * 101),
        _connect_payload(operation_id="op/connect"),
        _connect_payload(expected_connection_generation=-1),
        _connect_payload(expected_connection_generation="zero"),
        _connect_payload(github_repo_name="utask"),
        {"operation_id": "op-1", "expected_connection_generation": 0},
        {"github_repo_id": "1", "expected_connection_generation": 0},
        {"github_repo_id": "1", "operation_id": "op-1"},
    ],
)
def test_repository_input_rejects_invalid_payloads(payload):
    assert not RepositoryInputSerializer(data=payload).is_valid(), payload


@pytest.mark.case_id("TC_US3_03_010")
def test_disconnect_input_requires_operation_and_generation_only():
    valid = DisconnectRepositorySerializer(
        data={"operation_id": "op-disconnect-1", "expected_connection_generation": 2}
    )
    assert valid.is_valid(), valid.errors

    with_repo = DisconnectRepositorySerializer(
        data={
            "operation_id": "op-disconnect-1",
            "expected_connection_generation": 2,
            "github_repo_id": "123456",
        }
    )
    assert not with_repo.is_valid()
    assert "github_repo_id" in with_repo.errors

    assert not DisconnectRepositorySerializer(data={"operation_id": "op-1"}).is_valid()
    assert not DisconnectRepositorySerializer(
        data={"operation_id": "..", "expected_connection_generation": 0}
    ).is_valid()


@pytest.mark.case_id("TC_US3_03_001")
@override_settings(WORK_GITHUB_CONNECTION_ENABLED=False)
def test_start_operation_reports_integration_unavailable_when_disabled():
    with pytest.raises(CoreAPIError) as exc_info:
        start_operation(
            SimpleNamespace(id=uuid4()),
            uuid4(),
            _connect_payload(),
            "work.github.connect",
            "bearer-token",
        )

    assert exc_info.value.status_code == 503
    assert exc_info.value.code == "INTEGRATION_UNAVAILABLE"


_DEFAULT_OP_ID = "op-connect-1"


def _make_project(project_id, **overrides):
    defaults = {
        "pk": project_id,
        "github_repo_id": "123456",
        "github_repo_owner": "utask-org",
        "github_repo_name": "utask-repo",
        "github_default_branch": "main",
        "github_operation_id": _DEFAULT_OP_ID,
        "github_connection_status": "CONNECTED",
        "github_connection_generation": 2,
        "github_connection_version": 3,
        "github_synced_at": datetime(2026, 12, 9, 10, 0, tzinfo=UTC),
        "version": 1,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_fact(project_id, **overrides):
    defaults = {
        "project_id": project_id,
        "operation_id": _DEFAULT_OP_ID,
        "generation": 2,
        "source_version": 3,
        "status": "CONNECTED",
        "repo_id": "123456",
        "repo_owner": "utask-org",
        "repo_name": "utask-repo",
        "default_branch": "main",
        "synced_at": datetime(2026, 12, 9, 10, 5, tzinfo=UTC),
    }
    defaults.update(overrides)
    return ConnectionFact(**defaults)


@pytest.mark.case_id("TC_US3_03_001")
def test_repository_data_marks_pending_operation_even_without_prepared_payload():
    project = _make_project(uuid4())
    pending = SimpleNamespace(state="NEW", operation_id="op-pending-new", prepared=None)

    with (
        patch("apps.integrations.services.operations.command_generation", return_value=3),
        patch("apps.integrations.services.operations.pending_operation", return_value=pending),
    ):
        data = repository_data(project)

    assert data["status"] == "PENDING"
    assert data["operation_id"] == "op-pending-new"
    assert data["github_repo_id"] == "123456"
    assert data["command_generation"] == 3


@pytest.mark.case_id("TC_US3_03_005", "TC_US3_03_006")
def test_apply_connection_locked_guards_project_staleness_conflict_and_noop():
    project_id = uuid4()
    project = _make_project(project_id)

    # Wrong project_id -> 503 source_error
    foreign_fact = _make_fact(uuid4())
    with pytest.raises(CoreAPIError) as wrong_proj:
        apply_connection_locked(project, foreign_fact, None)
    assert wrong_proj.value.status_code == 503

    # Stale incoming generation/version -> False (ignored)
    stale_fact = _make_fact(project_id, generation=2, source_version=2)
    assert apply_connection_locked(project, stale_fact, None) is False

    # Same generation/version with conflicting repo_name -> 409 SOURCE_VERSION_CONFLICT
    conflict_fact = _make_fact(project_id, repo_name="different-repo")
    with pytest.raises(CoreAPIError) as conflict_exc:
        apply_connection_locked(project, conflict_fact, None)
    assert conflict_exc.value.status_code == 409
    assert conflict_exc.value.code == "SOURCE_VERSION_CONFLICT"

    # Identical state -> False (no-op)
    identical_fact = _make_fact(project_id)
    assert apply_connection_locked(project, identical_fact, None) is False


@pytest.mark.case_id("TC_US3_03_001")
def test_reconcile_connection_validates_locks_project_and_delegates():
    project_id = uuid4()
    project = _make_project(project_id)
    fact = _make_fact(project_id, source_version=4)

    with (
        patch(
            "apps.integrations.services.repositories.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch(
            "apps.integrations.services.repositories.lock_project", return_value=project
        ) as mock_lock,
        patch(
            "apps.integrations.services.repositories.apply_connection_locked", return_value=True
        ) as mock_apply,
    ):
        changed = reconcile_connection(fact)

    assert changed is True
    mock_lock.assert_called_once_with(project_id)
    mock_apply.assert_called_once_with(project, fact, None)
