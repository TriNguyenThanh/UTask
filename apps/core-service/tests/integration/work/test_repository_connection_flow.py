"""US3-03: chấp nhận bất đồng bộ, đối soát kết nối và bảo toàn lịch sử Core."""

import json
from dataclasses import replace
from uuid import uuid4

import pytest
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.activities.models import WorkActivity
from apps.integrations.models import GitHubConnectionOperation, TaskGitHubLink
from apps.integrations.services.links import ingest_reference
from apps.integrations.services.operations import recover_operation
from apps.messaging.models import OutboxEvent
from common.errors import CoreAPIError
from infrastructure.integration import ReferenceFact

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _request_connect(scope, *, generation=0, repo_id="123456", operation_id="connect-main"):
    return scope.clients["leader"].post(
        scope.repository_url,
        {
            "github_repo_id": repo_id,
            "operation_id": operation_id,
            "expected_connection_generation": generation,
        },
        format="json",
    )


def _finish(scope, operation_id):
    operation = GitHubConnectionOperation.objects.get(
        project=scope.project, operation_id=operation_id
    )
    assert operation.state == "CONFIRM"
    assert operation.accepted_at is not None
    assert recover_operation(operation.pk) is True
    operation.refresh_from_db()
    scope.project.refresh_from_db()
    assert operation.state == "CONFIRMED"
    return operation


@pytest.mark.case_id("TC_US3_03_001", "TC_US3_03_008", "TC_US3_03_014")
def test_connect_is_pending_until_recovery_then_persists_metadata_and_audit(
    work_story, integration_service
):
    scope = work_story
    response = _request_connect(scope)
    assert response.status_code == 202, response.content
    assert response.json()["data"]["status"] == "PENDING"
    assert response.json()["data"]["operation_id"] == "connect-main"
    scope.project.refresh_from_db()
    assert scope.project.github_connection_status != "CONNECTED"
    assert scope.project.github_repo_id is None
    request_activity = WorkActivity.objects.get(
        project=scope.project, verb="github_connection_requested"
    )
    assert request_activity.actor_user_id == scope.leader.pk
    assert json.loads(request_activity.new_value) == {
        "operation_id": "connect-main",
        "action": "CONNECT",
    }
    assert OutboxEvent.objects.filter(
        aggregate_id=str(scope.project.pk), event_type="project.repository.requested"
    ).exists()
    integration_service.prepare.assert_called_once()
    integration_service.confirm.assert_not_called()

    operation = _finish(scope, "connect-main")
    response = scope.clients["member"].get(scope.repository_url)
    assert response.status_code == 200, response.content
    data = response.json()["data"]
    assert data["github_repo_id"] == "123456"
    assert data["github_repo_owner"] == "utask-team"
    assert data["github_repo_name"] == "demo-repo"
    assert data["github_default_branch"] == "main"
    assert data["status"] == "CONNECTED"
    assert data["connection_generation"] == 1
    assert data["command_generation"] == 1
    assert data["synced_at"] is not None
    assert scope.project.github_synced_at == parse_datetime(operation.result["synced_at"])
    synced_at = scope.project.github_synced_at
    second_read = scope.clients["leader"].get(scope.repository_url)
    assert second_read.status_code == 200
    assert second_read.json()["data"] == data
    scope.project.refresh_from_db()
    assert scope.project.github_synced_at == synced_at
    assert WorkActivity.objects.filter(
        project=scope.project,
        field="github_connection_status",
        actor_user_id__isnull=True,
    ).exists()
    assert OutboxEvent.objects.filter(
        aggregate_id=str(scope.project.pk), event_type="project.repository.updated"
    ).exists()


@pytest.mark.case_id("TC_US3_03_002")
@pytest.mark.parametrize("method", ["post", "delete"])
@pytest.mark.parametrize(
    ("actor", "status", "code"),
    [
        pytest.param(
            "member",
            403,
            "LEADER_PERMISSION_REQUIRED",
            marks=pytest.mark.case_id("TC_US3_03_003"),
        ),
        ("teacher", 403, "TEACHER_MUTATION_RESTRICTED"),
        ("outsider", 404, "RESOURCE_NOT_FOUND"),
    ],
)
def test_only_leader_may_connect_or_disconnect(
    work_story, integration_service, method, actor, status, code
):
    payload = {"operation_id": "forbidden-operation", "expected_connection_generation": 0}
    if method == "post":
        payload["github_repo_id"] = "123456"
    response = getattr(work_story.clients[actor], method)(
        work_story.repository_url, payload, format="json"
    )
    assert response.status_code == status, response.content
    assert response.json()["error"]["code"] == code
    assert not GitHubConnectionOperation.objects.filter(project=work_story.project).exists()
    work_story.project.refresh_from_db()
    assert work_story.project.github_repo_id is None
    assert not WorkActivity.objects.filter(
        project=work_story.project, verb="github_connection_requested"
    ).exists()
    integration_service.prepare.assert_not_called()


@pytest.mark.case_id("TC_US3_03_005")
def test_pending_connection_rejects_a_second_operation(work_story, integration_service):
    first = _request_connect(work_story)
    assert first.status_code == 202, first.content
    second = _request_connect(
        work_story, generation=1, repo_id="654321", operation_id="connect-another"
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "OPERATION_CONFLICT"
    assert GitHubConnectionOperation.objects.filter(project=work_story.project).count() == 1
    integration_service.prepare.assert_called_once()


@pytest.mark.case_id("TC_US3_03_006")
def test_stale_connection_generation_never_reaches_integration(
    connected_story, integration_service
):
    response = _request_connect(connected_story, generation=0)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "VERSION_CONFLICT"
    connected_story.project.refresh_from_db()
    assert connected_story.project.github_repo_id == "123456"
    assert connected_story.project.github_connection_generation == 1
    assert not GitHubConnectionOperation.objects.filter(project=connected_story.project).exists()
    integration_service.prepare.assert_not_called()


@pytest.mark.case_id("TC_US3_03_001")
def test_disabled_connection_feature_returns_unavailable(work_story, integration_service, settings):
    """Kiểm tra điều kiện bật tính năng của ca kết nối, không giả vờ đã kết nối."""
    settings.WORK_GITHUB_CONNECTION_ENABLED = False
    response = _request_connect(work_story)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "INTEGRATION_UNAVAILABLE"
    assert not GitHubConnectionOperation.objects.filter(project=work_story.project).exists()
    integration_service.prepare.assert_not_called()


@pytest.mark.case_id("TC_US3_03_007")
@pytest.mark.parametrize(
    ("status", "code"),
    [(403, "INTEGRATION_403"), (404, "INTEGRATION_404"), (503, "INTEGRATION_UNAVAILABLE")],
)
def test_repository_outside_provider_access_is_never_connected(
    work_story, integration_service, status, code
):
    integration_service.prepare.side_effect = CoreAPIError(
        code, "Chưa thể xác minh quyền truy cập kho GitHub.", status
    )
    response = _request_connect(work_story)
    assert response.status_code == status, response.content
    assert response.json()["error"]["code"] == code
    work_story.project.refresh_from_db()
    assert work_story.project.github_connection_status != "CONNECTED"
    assert work_story.project.github_repo_id is None
    operation = GitHubConnectionOperation.objects.get(project=work_story.project)
    assert operation.accepted_at is None
    assert operation.state == ("NEW" if status == 503 else "FAILED")
    assert operation.last_error == "CoreAPIError"
    integration_service.confirm.assert_not_called()


@pytest.mark.case_id("TC_US3_03_010", "TC_US3_03_011", "TC_US3_03_014")
def test_leader_disconnects_then_reconnects_with_current_generation(
    work_story, integration_service
):
    scope = work_story
    connected = _request_connect(scope)
    assert connected.status_code == 202, connected.content
    _finish(scope, "connect-main")
    disconnected = scope.clients["leader"].delete(
        scope.repository_url,
        {"operation_id": "disconnect-main", "expected_connection_generation": 1},
        format="json",
    )
    assert disconnected.status_code == 202, disconnected.content
    assert disconnected.json()["data"]["status"] == "PENDING"
    scope.project.refresh_from_db()
    assert scope.project.github_repo_id == "123456"
    _finish(scope, "disconnect-main")
    assert scope.project.github_connection_status == "DISCONNECTED"
    assert scope.project.github_repo_id is None
    assert scope.project.github_connection_generation == 2

    reconnected = _request_connect(scope, generation=2, operation_id="reconnect-main")
    assert reconnected.status_code == 202, reconnected.content
    _finish(scope, "reconnect-main")
    assert scope.project.github_connection_status == "CONNECTED"
    assert scope.project.github_repo_id == "123456"
    assert scope.project.github_connection_generation == 3
    requested = list(
        WorkActivity.objects.filter(project=scope.project, verb="github_connection_requested")
    )
    assert len(requested) == 3
    assert all(row.actor_user_id == scope.leader.pk for row in requested)
    assert {json.loads(row.new_value)["action"] for row in requested} == {"CONNECT", "DISCONNECT"}
    assert integration_service.prepare.call_count == 3
    assert integration_service.confirm.call_count == 3


@pytest.mark.case_id("TC_US3_03_013")
def test_changing_main_repository_retains_old_links_but_fences_confirmation(
    connected_story, integration_service
):
    scope = connected_story
    fact = ReferenceFact(
        project_id=scope.project.pk,
        repo_id="123456",
        generation=1,
        source_version=1,
        link_type="PULL_REQUEST",
        ref_id="42",
        title="Tham chiếu kho cũ",
        status="OPEN",
        url="https://github.com/utask-team/demo-repo/pull/42",
        is_verified=True,
        synced_at=timezone.now(),
    )
    confirmed, _ = ingest_reference(scope.task.pk, fact)
    confirm = scope.clients["member"].post(
        f"{scope.task_url}github-links/{confirmed.pk}/confirm/",
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert confirm.status_code == 200, confirm.content
    pending, _ = ingest_reference(
        scope.task.pk,
        replace(fact, ref_id="43", url="https://github.com/utask-team/demo-repo/pull/43"),
    )
    switched = _request_connect(scope, generation=1, repo_id="654321", operation_id="switch-main")
    assert switched.status_code == 202, switched.content
    _finish(scope, "switch-main")
    assert scope.project.github_repo_id == "654321"
    assert scope.project.github_connection_generation == 2
    listed = scope.clients["member"].get(scope.task_url + "github-links/")
    assert listed.status_code == 200, listed.content
    assert {row["id"] for row in listed.json()["data"]} == {str(confirmed.pk), str(pending.pk)}
    rejected = scope.clients["member"].post(
        f"{scope.task_url}github-links/{pending.pk}/confirm/",
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "VERSION_CONFLICT"
    assert TaskGitHubLink.objects.filter(task=scope.task, deleted_at__isnull=True).count() == 2
    confirmed.refresh_from_db()
    pending.refresh_from_db()
    assert confirmed.confirmation_status == "CONFIRMED"
    assert pending.confirmation_status == "PENDING"
