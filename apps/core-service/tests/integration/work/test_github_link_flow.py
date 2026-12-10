"""US1-01: liên kết thủ công và tiếp nhận dữ kiện đã xác minh, không gọi GitHub."""

from dataclasses import asdict, replace
from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from apps.activities.models import WorkActivity
from apps.integrations.consumer import apply_reference_event
from apps.integrations.models import GitHubConnectionOperation, TaskGitHubLink
from apps.integrations.services.links import ingest_reference
from apps.projects.models import ProjectMember
from common.errors import CoreAPIError
from common.serialization import json_value
from infrastructure.integration import ReferenceFact

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _reference(scope, **changes):
    fact = ReferenceFact(
        project_id=scope.project.pk,
        repo_id="123456",
        generation=1,
        source_version=1,
        link_type="PULL_REQUEST",
        ref_id="42",
        title="Hoàn thành chức năng quản lý công việc",
        status="OPEN",
        url="https://github.com/utask-team/demo-repo/pull/42",
        is_verified=True,
        synced_at=timezone.now(),
    )
    return replace(fact, **changes)


@pytest.mark.case_id("TC_US1_01_001", "TC_US1_01_016")
@pytest.mark.parametrize(
    ("link_type", "ref", "normalized"),
    [
        ("PULL_REQUEST", "#42", "42"),
        ("BRANCH", "feat/us3-04", "feat/us3-04"),
        ("COMMIT", "a1b2c3d", "a1b2c3d"),
    ],
)
def test_member_links_main_repository_without_personal_github_connection(
    connected_story, integration_service, link_type, ref, normalized
):
    scope = connected_story
    member = ProjectMember.objects.get(project=scope.project, user_id=scope.member.pk)
    assert member.github_username is None
    response = scope.clients["member"].post(
        scope.task_url + "github-links/",
        {"link_type": link_type, "github_ref_id": ref},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == 201, response.content
    data = response.json()["data"]
    assert data["link_type"] == link_type
    assert data["github_ref_id"] == normalized
    assert data["confirmation_status"] == "CONFIRMED"
    link = TaskGitHubLink.objects.get(pk=data["id"])
    assert link.task_id == scope.task.pk
    assert link.github_repo_id == scope.project.github_repo_id
    assert link.connection_generation == scope.project.github_connection_generation
    assert link.confirmed_by_user_id == scope.member.pk
    assert link.confirmed_at is not None
    call = integration_service.verify_reference.call_args.kwargs
    assert call["repo_id"] == "123456"
    assert call["actor"] == scope.member
    assert call["github_ref_id"] == normalized


@pytest.mark.case_id("TC_US1_01_005")
@pytest.mark.parametrize("pending", [False, True])
def test_unconnected_or_pending_repository_rejects_manual_links(
    work_story, integration_service, pending
):
    if pending:
        GitHubConnectionOperation.objects.create(
            project=work_story.project,
            operation_id="pending-connect",
            actor_user_id=work_story.leader.pk,
            action="CONNECT",
            payload_hash="a" * 64,
            request_body={},
        )
    response = work_story.clients["member"].post(
        work_story.task_url + "github-links/",
        {"link_type": "PULL_REQUEST", "github_ref_id": "42"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == (409 if pending else 400)
    assert response.json()["error"]["code"] == (
        "VERSION_CONFLICT" if pending else "INVALID_OPERATION"
    )
    assert not TaskGitHubLink.objects.filter(task=work_story.task).exists()
    integration_service.verify_reference.assert_not_called()


@pytest.mark.case_id("TC_US1_01_007")
@pytest.mark.parametrize("failure", ["not_found", "unverified"])
def test_missing_or_unverified_reference_is_not_persisted(
    connected_story, integration_service, failure
):
    scope = connected_story
    if failure == "not_found":
        integration_service.verify_reference.side_effect = CoreAPIError(
            "INTEGRATION_404", "Không tìm thấy dữ liệu GitHub được yêu cầu.", 404
        )
    else:
        integration_service.verify_reference.return_value = _reference(scope, is_verified=False)
    response = scope.clients["member"].post(
        scope.task_url + "github-links/",
        {"link_type": "PULL_REQUEST", "github_ref_id": "42"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == (404 if failure == "not_found" else 503)
    assert response.json()["error"]["code"] == (
        "INTEGRATION_404" if failure == "not_found" else "INTEGRATION_UNAVAILABLE"
    )
    assert not TaskGitHubLink.objects.filter(task=scope.task).exists()


@pytest.mark.case_id("TC_US1_01_018")
@pytest.mark.parametrize("action", ["create", "confirm", "delete"])
@pytest.mark.parametrize(
    ("actor", "status", "code"),
    [
        ("unassigned", 403, "PERMISSION_DENIED"),
        ("outsider", 404, "RESOURCE_NOT_FOUND"),
        ("teacher", 403, "TEACHER_MUTATION_RESTRICTED"),
    ],
)
def test_link_permission_matrix_preserves_pending_candidate(
    connected_story, integration_service, action, actor, status, code
):
    scope = connected_story
    candidate, _ = ingest_reference(scope.task.pk, _reference(scope))
    before_history = WorkActivity.objects.filter(task=scope.task).count()
    client = scope.clients[actor]
    url = scope.task_url + "github-links/"
    if action == "create":
        response = client.post(
            url,
            {"link_type": "PULL_REQUEST", "github_ref_id": "42"},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        )
    elif action == "confirm":
        response = client.post(
            f"{url}{candidate.pk}/confirm/",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        )
    else:
        response = client.delete(f"{url}{candidate.pk}/")
    assert response.status_code == status, response.content
    assert response.json()["error"]["code"] == code
    candidate.refresh_from_db()
    assert candidate.deleted_at is None
    assert candidate.confirmation_status == "PENDING"
    assert TaskGitHubLink.objects.filter(task=scope.task).count() == 1
    assert WorkActivity.objects.filter(task=scope.task).count() == before_history
    integration_service.verify_reference.assert_not_called()


@pytest.mark.case_id("TC_US1_01_019")
def test_member_confirms_verified_pending_candidate(connected_story, integration_service):
    scope = connected_story
    candidate, _ = ingest_reference(scope.task.pk, _reference(scope))
    assert candidate.confirmation_status == "PENDING"
    response = scope.clients["member"].post(
        f"{scope.task_url}github-links/{candidate.pk}/confirm/",
        {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert response.status_code == 200, response.content
    assert response.json()["data"]["confirmation_status"] == "CONFIRMED"
    candidate.refresh_from_db()
    assert candidate.confirmed_by_user_id == scope.member.pk
    assert candidate.confirmed_at is not None
    assert WorkActivity.objects.filter(
        task=scope.task, verb="confirmed", actor_user_id=scope.member.pk, field="github_links"
    ).exists()
    integration_service.verify_reference.assert_not_called()


@pytest.mark.case_id("TC_US1_01_020")
@pytest.mark.parametrize("missing_key", [False, True])
def test_confirmation_requires_verified_candidate_and_idempotency_key(
    connected_story, integration_service, missing_key
):
    scope = connected_story
    candidate, _ = ingest_reference(scope.task.pk, _reference(scope))
    if not missing_key:
        TaskGitHubLink.objects.filter(pk=candidate.pk).update(is_verified=False)
    headers = {} if missing_key else {"HTTP_IDEMPOTENCY_KEY": str(uuid4())}
    response = scope.clients["member"].post(
        f"{scope.task_url}github-links/{candidate.pk}/confirm/",
        {},
        format="json",
        **headers,
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == (
        "IDEMPOTENCY_KEY_REQUIRED" if missing_key else "INVALID_OPERATION"
    )
    candidate.refresh_from_db()
    assert candidate.confirmation_status == "PENDING"
    assert candidate.confirmed_at is None
    integration_service.verify_reference.assert_not_called()


@pytest.mark.case_id("TC_US1_01_008")
def test_reference_replay_older_version_and_conflicting_snapshot(connected_story):
    scope = connected_story
    fact = _reference(scope, source_version=2)
    first, changed = ingest_reference(scope.task.pk, fact)
    assert changed is True
    before_history = WorkActivity.objects.filter(task=scope.task).count()
    replay, changed = ingest_reference(scope.task.pk, fact)
    assert changed is False
    assert replay.pk == first.pk
    _, changed = ingest_reference(scope.task.pk, replace(fact, source_version=1, title="Cũ"))
    assert changed is False
    with pytest.raises(CoreAPIError) as exc:
        ingest_reference(scope.task.pk, replace(fact, title="Nội dung khác cùng phiên bản"))
    assert exc.value.status_code == 409
    assert exc.value.code == "SOURCE_VERSION_CONFLICT"
    first.refresh_from_db()
    assert first.github_title == fact.title
    assert first.source_version == 2
    assert TaskGitHubLink.objects.filter(task=scope.task).count() == 1
    assert WorkActivity.objects.filter(task=scope.task).count() == before_history


@pytest.mark.case_id("TC_US1_01_021")
def test_manual_link_http_replay_does_not_duplicate_or_reverify(
    connected_story, integration_service
):
    scope = connected_story
    url = scope.task_url + "github-links/"
    client = scope.clients["member"]
    headers = {"HTTP_IDEMPOTENCY_KEY": str(uuid4())}
    payload = {"link_type": "PULL_REQUEST", "github_ref_id": "#42"}
    first = client.post(url, payload, format="json", **headers)
    assert first.status_code == 201, first.content
    replay = client.post(url, payload, format="json", **headers)
    assert replay.status_code == 201
    assert replay.json()["data"] == first.json()["data"]
    changed = client.post(url, {**payload, "github_ref_id": "43"}, format="json", **headers)
    assert changed.status_code == 422
    assert changed.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_PAYLOAD"
    assert TaskGitHubLink.objects.filter(task=scope.task).count() == 1
    assert integration_service.verify_reference.call_count == 1


@pytest.mark.case_id("TC_US1_01_022")
def test_unlink_soft_deletes_records_actor_and_never_calls_github(
    connected_story, integration_service
):
    scope = connected_story
    created = scope.clients["member"].post(
        scope.task_url + "github-links/",
        {"link_type": "BRANCH", "github_ref_id": "feat/us3-04"},
        format="json",
        HTTP_IDEMPOTENCY_KEY=str(uuid4()),
    )
    assert created.status_code == 201, created.content
    link_id = created.json()["data"]["id"]
    integration_service.reset_mock()
    detail_url = f"{scope.task_url}github-links/{link_id}/"
    response = scope.clients["member"].delete(detail_url)
    assert response.status_code == 200
    assert response.json()["data"]["unlinked_id"] == link_id
    listed = scope.clients["member"].get(scope.task_url + "github-links/")
    assert listed.status_code == 200
    assert listed.json()["data"] == []
    repeated = scope.clients["member"].delete(detail_url)
    assert repeated.status_code == 404
    assert repeated.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
    assert TaskGitHubLink.objects.get(pk=link_id).deleted_at is not None
    assert (
        WorkActivity.objects.filter(
            task=scope.task, field="github_links", verb="unlinked", actor_user_id=scope.member.pk
        ).count()
        == 1
    )
    assert integration_service.mock_calls == []


@pytest.mark.case_id("TC_US1_01_013")
def test_merged_pull_request_updates_link_without_completing_task(connected_story):
    scope = connected_story
    fact = _reference(scope)
    candidate, _ = ingest_reference(scope.task.pk, fact)
    before_state = scope.task.state_id
    updated, changed = ingest_reference(
        scope.task.pk,
        replace(
            fact,
            source_version=2,
            status="MERGED",
            synced_at=fact.synced_at + timedelta(minutes=1),
        ),
    )
    assert changed is True
    assert updated.pk == candidate.pk
    assert updated.github_status == "MERGED"
    links = scope.clients["member"].get(scope.task_url + "github-links/")
    assert links.status_code == 200
    assert links.json()["data"][0]["github_status"] == "MERGED"
    detail = scope.clients["member"].get(scope.task_url)
    assert detail.status_code == 200
    assert detail.json()["data"]["state_id"] == str(before_state)
    assert detail.json()["data"]["completed_at"] is None
    scope.task.refresh_from_db()
    assert scope.task.state.group != "COMPLETED"
    assert scope.task.version == 1


@pytest.mark.case_id("TC_US1_01_023")
@pytest.mark.parametrize("mismatch", ["project", "repo", "generation", "task_code"])
def test_reference_consumer_ignores_foreign_or_stale_source(connected_story, mismatch):
    scope = connected_story
    fact = _reference(scope)
    payload = json_value(asdict(fact))
    payload["task_code"] = f"{scope.project.identifier}-{scope.task.sequence_id}"
    if mismatch == "project":
        payload["project_id"] = str(uuid4())
    elif mismatch == "repo":
        payload["repo_id"] = "999999"
    elif mismatch == "generation":
        payload["generation"] = 2
    else:
        payload["task_code"] = f"{scope.project.identifier}-9999"
    event = {
        "event_id": str(uuid4()),
        "event_type": "integration.github.reference.detected",
        "event_version": 1,
        "aggregate_id": payload["project_id"],
        "occurred_at": timezone.now().isoformat(),
        "trace_id": str(uuid4()),
        "producer": "integration-service",
        "payload": payload,
    }
    # Integration chưa phát dữ kiện từ webhook push/PR; chỉ kiểm tầng consumer Core.
    # Nguồn: apps/integrations/consumer.py:130-166 và giới hạn trong đặc tả test case.
    assert apply_reference_event(event) == 0
    assert not TaskGitHubLink.objects.filter(task=scope.task).exists()
