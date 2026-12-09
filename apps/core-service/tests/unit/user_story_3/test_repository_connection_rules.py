"""Unit tests for US3-05: GitHub repository connection input rules and availability guard.

Nguồn yêu cầu: tests/user_story_3.md (US3-05) và tests/user_story_3_test_cases.xlsx.
Phạm vi: apps/integrations/serializers/repositories.py,
apps/integrations/services/operations.py::start_operation.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.test import override_settings

from apps.integrations.serializers.repositories import (
    DisconnectRepositorySerializer,
    RepositoryInputSerializer,
)
from apps.integrations.services.operations import start_operation
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


def _connect_payload(**overrides):
    payload = {
        "github_repo_id": "123456",
        "operation_id": "op-connect-1",
        "expected_connection_generation": 0,
    }
    payload.update(overrides)
    return payload


@pytest.mark.case_id("TC_US3_05_001", "TC_US3_05_004")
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


@pytest.mark.case_id("TC_US3_05_004")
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


@pytest.mark.case_id("TC_US3_05_010")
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


@pytest.mark.case_id("TC_US3_05_001")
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
