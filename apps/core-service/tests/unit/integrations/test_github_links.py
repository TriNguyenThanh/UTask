"""Unit tests for US1-01 GitHub task link validation, connection guards, and lifecycle."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from rest_framework.exceptions import NotFound

from apps.integrations.serializers.links import LinkInputSerializer
from apps.integrations.services import links as link_service
from common.errors import CoreAPIError
from infrastructure.integration import ReferenceFact

pytestmark = pytest.mark.unit


def _make_fact(
    *,
    project_id=None,
    repo_id="repo-1",
    generation=1,
    source_version=1,
    link_type="PULL_REQUEST",
    ref_id="42",
    title="Fix bug",
    status="OPEN",
    url="https://github.com/org/repo/pull/42",
    is_verified=True,
    synced_at=None,
):
    return ReferenceFact(
        project_id=project_id or uuid4(),
        repo_id=repo_id,
        generation=generation,
        source_version=source_version,
        link_type=link_type,
        ref_id=ref_id,
        title=title,
        status=status,
        url=url,
        is_verified=is_verified,
        synced_at=synced_at or datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
    )


def _make_project(
    *,
    status="CONNECTED",
    repo_id="repo-1",
    generation=1,
    archived_at=None,
    deleted_at=None,
):
    return SimpleNamespace(
        pk=uuid4(),
        version=1,
        github_connection_status=status,
        github_repo_id=repo_id,
        github_connection_generation=generation,
        archived_at=archived_at,
        deleted_at=deleted_at,
    )


def _make_task(*, project=None, archived_at=None, deleted_at=None, assigned=False):
    assignments = MagicMock()
    assignments.filter.return_value.exists.return_value = assigned
    return SimpleNamespace(
        pk=uuid4(),
        project=project,
        version=1,
        state=SimpleNamespace(group="IN_PROGRESS"),
        assignments=assignments,
        completed_at=None,
        archived_at=archived_at,
        deleted_at=deleted_at,
    )


@pytest.mark.case_id("TC_US1_01_001", "TC_US1_01_002", "TC_US1_01_003")
@pytest.mark.parametrize(
    ("payload", "expected_ref"),
    [
        ({"link_type": "PULL_REQUEST", "github_ref_id": "#42"}, "42"),
        ({"link_type": "PULL_REQUEST", "github_ref_id": "42"}, "42"),
        ({"link_type": "COMMIT", "github_ref_id": "a1b2c3d"}, "a1b2c3d"),
        (
            {"link_type": "COMMIT", "github_ref_id": "0123456789abcdef" * 2 + "01234567"},
            "0123456789abcdef" * 2 + "01234567",
        ),
        ({"link_type": "BRANCH", "github_ref_id": "feat/us01-link"}, "feat/us01-link"),
    ],
)
def test_link_input_serializer_accepts_valid_refs_and_normalizes_pr(payload, expected_ref):
    serializer = LinkInputSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["github_ref_id"] == expected_ref


@pytest.mark.case_id("TC_US1_01_004")
@pytest.mark.parametrize(
    "payload",
    [
        {"link_type": "COMMIT", "github_ref_id": "a1b2c3"},
        {"link_type": "COMMIT", "github_ref_id": "a" * 41},
        {"link_type": "COMMIT", "github_ref_id": "g123456"},
        {"link_type": "PULL_REQUEST", "github_ref_id": "0"},
        {"link_type": "PULL_REQUEST", "github_ref_id": "-5"},
        {"link_type": "PULL_REQUEST", "github_ref_id": "abc"},
        {"link_type": "UNKNOWN", "github_ref_id": "main"},
    ],
)
def test_link_input_serializer_rejects_invalid_formats(payload):
    serializer = LinkInputSerializer(data=payload)
    assert not serializer.is_valid()


@pytest.mark.case_id("TC_US1_01_010")
def test_require_link_writer_enforces_membership_and_writable_state():
    actor = SimpleNamespace(id=uuid4())
    project = _make_project()
    unassigned_task = _make_task(project=project, assigned=False)
    assigned_task = _make_task(project=project, assigned=True)

    with (
        patch("apps.tasks.permissions.active_member", return_value=None),
        pytest.raises(NotFound),
    ):
        link_service.require_link_writer(project, actor, assigned_task)

    member = SimpleNamespace(role="MEMBER")
    with (
        patch("apps.tasks.permissions.active_member", return_value=member),
        pytest.raises(CoreAPIError) as denied_exc,
    ):
        link_service.require_link_writer(project, actor, unassigned_task)
    assert denied_exc.value.status_code == 403
    assert denied_exc.value.code == "PERMISSION_DENIED"

    leader = SimpleNamespace(role="LEADER")
    archived_project = _make_project(archived_at=datetime.now(UTC))
    with (
        patch("apps.tasks.permissions.active_member", return_value=leader),
        pytest.raises(CoreAPIError) as exc_info,
    ):
        link_service.require_link_writer(archived_project, actor, assigned_task)
    assert exc_info.value.code == "INVALID_OPERATION"

    with patch("apps.tasks.permissions.active_member", return_value=member):
        link_service.require_link_writer(project, actor, assigned_task)

    with patch("apps.tasks.permissions.active_member", return_value=leader):
        link_service.require_link_writer(project, actor, unassigned_task)


@pytest.mark.case_id("TC_US1_01_005", "TC_US1_01_006", "TC_US1_01_007")
def test_require_connection_covers_all_branches():
    project = _make_project()
    fact = _make_fact(project_id=project.pk, repo_id="repo-1", generation=1)

    with (
        patch("apps.integrations.services.operations.pending_operation", return_value=True),
        pytest.raises(CoreAPIError) as pending_exc,
    ):
        link_service.require_connection(project)
    assert pending_exc.value.status_code == 409
    assert pending_exc.value.code == "VERSION_CONFLICT"

    disconnected = _make_project(status="DISCONNECTED", repo_id="")
    with (
        patch("apps.integrations.services.operations.pending_operation", return_value=False),
        pytest.raises(CoreAPIError) as dis_exc,
    ):
        link_service.require_connection(disconnected)
    assert dis_exc.value.status_code == 400
    assert dis_exc.value.code == "INVALID_OPERATION"

    wrong_repo_fact = _make_fact(project_id=project.pk, repo_id="repo-9999", generation=1)
    with (
        patch("apps.integrations.services.operations.pending_operation", return_value=False),
        pytest.raises(CoreAPIError) as mismatch_exc,
    ):
        link_service.require_connection(project, wrong_repo_fact)
    assert mismatch_exc.value.status_code == 409
    assert mismatch_exc.value.code == "VERSION_CONFLICT"

    wrong_gen_fact = _make_fact(project_id=project.pk, repo_id="repo-1", generation=0)
    with (
        patch("apps.integrations.services.operations.pending_operation", return_value=False),
        pytest.raises(CoreAPIError) as gen_exc,
    ):
        link_service.require_connection(project, wrong_gen_fact)
    assert gen_exc.value.status_code == 409

    with patch("apps.integrations.services.operations.pending_operation", return_value=False):
        link_service.require_connection(project, fact)


@pytest.mark.case_id("TC_US1_01_007")
def test_confirm_link_locked_covers_all_branches():
    actor = SimpleNamespace(id=uuid4())
    project = _make_project(repo_id="repo-1", generation=2)
    task = _make_task(project=project)

    stale_link = SimpleNamespace(
        github_repo_id="repo-other",
        connection_generation=2,
        confirmation_status="PENDING",
        is_verified=True,
    )
    with pytest.raises(CoreAPIError) as stale_exc:
        link_service.confirm_link_locked(project, task, stale_link, actor)
    assert stale_exc.value.status_code == 409

    already_confirmed = SimpleNamespace(
        github_repo_id="repo-1",
        connection_generation=2,
        confirmation_status="CONFIRMED",
        is_verified=True,
    )
    with patch("apps.integrations.services.links.require_connection"):
        assert link_service.confirm_link_locked(project, task, already_confirmed, actor) is False

    unverified = SimpleNamespace(
        github_repo_id="repo-1",
        connection_generation=2,
        confirmation_status="PENDING",
        is_verified=False,
    )
    with (
        patch("apps.integrations.services.links.require_connection"),
        pytest.raises(CoreAPIError) as unverified_exc,
    ):
        link_service.confirm_link_locked(project, task, unverified, actor)
    assert unverified_exc.value.code == "INVALID_OPERATION"

    candidate = MagicMock(
        github_repo_id="repo-1",
        connection_generation=2,
        confirmation_status="PENDING",
        is_verified=True,
    )
    with (
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.link_event") as mock_event,
    ):
        changed = link_service.confirm_link_locked(project, task, candidate, actor)
    assert changed is True
    assert candidate.confirmation_status == "CONFIRMED"
    assert candidate.confirmed_by_user_id == actor.id
    candidate.save.assert_called_once()
    mock_event.assert_called_once_with(project, task, candidate, actor.id, "confirmed")


@pytest.mark.case_id(
    "TC_US1_01_008", "TC_US1_01_009", "TC_US1_01_012", "TC_US1_01_013", "TC_US1_01_014"
)
def test_ingest_reference_handles_duplicates_tombstones_merged_pr_and_creation():
    project = _make_project(repo_id="repo-1", generation=1)
    task = _make_task(project=project)
    base_time = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
    later_time = base_time + timedelta(minutes=5)

    deleted_task = _make_task(project=project, deleted_at=base_time)
    fact_ok = _make_fact(project_id=project.pk, repo_id="repo-1", generation=1, synced_at=base_time)
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch(
            "apps.integrations.services.links.lock_subject", return_value=(project, deleted_task)
        ),
        pytest.raises(NotFound),
    ):
        link_service.ingest_reference(deleted_task.pk, fact_ok)

    # Incoming older than current -> no-op
    existing_link = MagicMock(
        connection_generation=1,
        source_version=5,
        github_title="Fix bug",
        github_status="OPEN",
        github_url="https://github.com/org/repo/pull/42",
        is_verified=True,
        synced_at=later_time,
    )
    qs_active = MagicMock()
    qs_active.filter.return_value.first.return_value = existing_link
    older_fact = _make_fact(
        project_id=project.pk, repo_id="repo-1", generation=1, source_version=4, synced_at=base_time
    )
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value = qs_active
        res_link, changed = link_service.ingest_reference(task.pk, older_fact)
    assert res_link is existing_link
    assert changed is False

    # Same version, stale verified snapshot -> no-op
    stale_verified = _make_fact(
        project_id=project.pk,
        repo_id="repo-1",
        generation=1,
        source_version=5,
        status="MERGED",
        synced_at=base_time,
    )
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value = qs_active
        res_link, changed = link_service.ingest_reference(
            task.pk, stale_verified, verified_snapshot=True
        )
    assert changed is False

    # Same version, changed metadata without verified_snapshot -> 409 SOURCE_VERSION_CONFLICT
    conflict_fact = _make_fact(
        project_id=project.pk,
        repo_id="repo-1",
        generation=1,
        source_version=5,
        status="MERGED",
        synced_at=later_time,
    )
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value = qs_active
        with pytest.raises(CoreAPIError) as conflict_exc:
            link_service.ingest_reference(task.pk, conflict_fact, verified_snapshot=False)
    assert conflict_exc.value.code == "SOURCE_VERSION_CONFLICT"

    # Same metadata, newer verified snapshot -> updates synced_at only
    existing_link.synced_at = base_time
    unchanged_newer = _make_fact(
        project_id=project.pk,
        repo_id="repo-1",
        generation=1,
        source_version=5,
        status="OPEN",
        synced_at=later_time,
    )
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value = qs_active
        _, changed = link_service.ingest_reference(task.pk, unchanged_newer, verified_snapshot=True)
    assert changed is False
    assert existing_link.synced_at == later_time
    existing_link.save.assert_called_once_with(update_fields=["synced_at"])

    # PR merged snapshot updates link metadata without changing task.state (TC_US1_01_013)
    merged_fact = _make_fact(
        project_id=project.pk,
        repo_id="repo-1",
        generation=1,
        source_version=6,
        status="MERGED",
        synced_at=later_time,
    )
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.link_event") as mock_event,
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value = qs_active
        res_link, changed = link_service.ingest_reference(
            task.pk, merged_fact, verified_snapshot=True
        )
    assert changed is True
    assert res_link.github_status == "MERGED"
    assert task.state.group == "IN_PROGRESS"
    assert task.completed_at is None
    mock_event.assert_called_once_with(project, task, existing_link, None, "updated")

    # Tombstone blocks auto-relink when allow_relink=False (TC_US1_01_012)
    tombstone = SimpleNamespace(connection_generation=1, source_version=6)
    qs_empty = MagicMock()
    qs_empty.filter.return_value.first.return_value = None
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value = qs_empty
        mock_mgr.filter.return_value.order_by.return_value.first.return_value = tombstone
        res_tomb, created = link_service.ingest_reference(task.pk, merged_fact, allow_relink=False)
    assert res_tomb is tombstone
    assert created is False

    # Fresh creation emits candidate_created
    created_obj = MagicMock()
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.link_event") as mock_event,
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value = qs_empty
        mock_mgr.filter.return_value.order_by.return_value.first.return_value = None
        mock_mgr.create.return_value = created_obj
        res_created, created = link_service.ingest_reference(
            task.pk, merged_fact, allow_relink=True
        )
    assert res_created is created_obj
    assert created is True
    mock_event.assert_called_once_with(project, task, created_obj, None, "candidate_created")


@pytest.mark.case_id("TC_US1_01_001", "TC_US1_01_008", "TC_US1_01_011")
def test_manual_link_confirm_link_and_unlink_flows():
    actor = SimpleNamespace(id=uuid4())
    project = _make_project(repo_id="repo-1", generation=1)
    task = _make_task(project=project)
    payload = {"link_type": "PULL_REQUEST", "github_ref_id": "42"}
    scope = {"actor": str(actor.id), "key": "k1"}

    # Replay completed receipt in manual_link
    completed_receipt = SimpleNamespace(status="COMPLETED", response_body={"ok": True})
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.lookup_receipt", return_value=completed_receipt),
        patch(
            "apps.integrations.services.links.replay_response", return_value="replayed"
        ) as mock_r,
    ):
        assert link_service.manual_link(actor, task.pk, payload, "tok", scope) == "replayed"
    mock_r.assert_called_once_with(completed_receipt)

    # Mismatched verified ref raises 503 source_error
    bad_fact = _make_fact(
        project_id=project.pk, repo_id="repo-1", generation=1, link_type="PULL_REQUEST", ref_id="99"
    )
    fake_client = MagicMock()
    fake_client.verify_reference.return_value = bad_fact
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.lookup_receipt", return_value=None),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.integration_client", return_value=fake_client),
        pytest.raises(CoreAPIError) as bad_exc,
    ):
        link_service.manual_link(actor, task.pk, payload, "tok", scope)
    assert bad_exc.value.status_code == 503

    # Happy manual_link without scope
    good_fact = _make_fact(
        project_id=project.pk, repo_id="repo-1", generation=1, link_type="PULL_REQUEST", ref_id="42"
    )
    fake_client.verify_reference.return_value = good_fact
    link_obj = MagicMock(created_by_user_id=None)
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.integration_client", return_value=fake_client),
        patch("apps.integrations.services.links.ingest_reference", return_value=(link_obj, True)),
        patch("apps.integrations.services.links.confirm_link_locked"),
        patch("apps.integrations.services.links.GitHubLinkSerializer") as mock_ser,
    ):
        mock_ser.return_value.data = {"id": "lnk-1"}
        resp = link_service.manual_link(actor, task.pk, payload, "tok", scope=None)
    assert resp.status_code == 201
    assert resp.data["data"] == {"id": "lnk-1"}

    # Unlink soft-deletes in UTask only and emits event (TC_US1_01_011)
    active_link = MagicMock(pk=uuid4(), deleted_at=None)
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
        patch("apps.integrations.services.links.link_event") as mock_event,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = active_link
        resp = link_service.unlink(actor, task.pk, active_link.pk)
    assert resp.status_code == 200
    assert resp.data["data"] == {"unlinked_id": str(active_link.pk)}
    assert active_link.deleted_at is not None
    active_link.save.assert_called_once_with(update_fields=["deleted_at"])
    mock_event.assert_called_once_with(project, task, active_link, actor.id, "unlinked")

    # Unlink missing link -> NotFound
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = None
        with pytest.raises(NotFound):
            link_service.unlink(actor, task.pk, uuid4())

    # confirm_link missing -> NotFound
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.claim_receipt", return_value=(MagicMock(), True)),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = None
        with pytest.raises(NotFound):
            link_service.confirm_link(actor, task.pk, uuid4(), scope)

    # confirm_link happy path & replay
    found_link = SimpleNamespace(pk=uuid4())
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.claim_receipt", return_value=(MagicMock(), False)),
        patch("apps.integrations.services.links.replay_response", return_value="confirmed-replay"),
    ):
        assert link_service.confirm_link(actor, task.pk, found_link.pk, scope) == "confirmed-replay"

    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.claim_receipt", return_value=(MagicMock(), True)),
        patch("apps.integrations.services.links.TaskGitHubLink.objects") as mock_mgr,
        patch("apps.integrations.services.links.confirm_link_locked") as mock_conf,
        patch("apps.integrations.services.links.GitHubLinkSerializer") as mock_ser,
        patch("apps.integrations.services.links.save_receipt", return_value="confirmed-200"),
    ):
        mock_mgr.select_for_update.return_value.filter.return_value.first.return_value = found_link
        mock_ser.return_value.data = {"id": str(found_link.pk)}
        assert link_service.confirm_link(actor, task.pk, found_link.pk, scope) == "confirmed-200"
    mock_conf.assert_called_once_with(project, task, found_link, actor)

    # manual_link in-progress receipt raises 409 CONCURRENT_MUTATION_IN_PROGRESS
    in_prog = SimpleNamespace(status="IN_PROGRESS", response_body=None)
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.lookup_receipt", return_value=in_prog),
        pytest.raises(CoreAPIError) as conc_exc,
    ):
        link_service.manual_link(actor, task.pk, payload, "tok", scope)
    assert conc_exc.value.status_code == 409
    assert conc_exc.value.code == "CONCURRENT_MUTATION_IN_PROGRESS"

    # manual_link with scope saves receipt
    with (
        patch(
            "apps.integrations.services.links.transaction.atomic", side_effect=lambda: nullcontext()
        ),
        patch("apps.integrations.services.links.lock_subject", return_value=(project, task)),
        patch("apps.integrations.services.links.require_link_writer"),
        patch("apps.integrations.services.links.lookup_receipt", return_value=None),
        patch("apps.integrations.services.links.claim_receipt", return_value=(MagicMock(), True)),
        patch("apps.integrations.services.links.require_connection"),
        patch("apps.integrations.services.links.integration_client", return_value=fake_client),
        patch("apps.integrations.services.links.ingest_reference", return_value=(link_obj, True)),
        patch("apps.integrations.services.links.confirm_link_locked"),
        patch("apps.integrations.services.links.GitHubLinkSerializer") as mock_ser,
        patch(
            "apps.integrations.services.links.save_receipt", return_value="saved-link-201"
        ) as mock_save,
    ):
        mock_ser.return_value.data = {"id": "lnk-scoped"}
        assert link_service.manual_link(actor, task.pk, payload, "tok", scope) == "saved-link-201"
    mock_save.assert_called_once()
