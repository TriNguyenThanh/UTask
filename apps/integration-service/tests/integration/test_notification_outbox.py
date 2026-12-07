"""Terminal GitHub failures and independent operational alert publishing."""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from django.db import transaction
from django.utils import timezone
from jsonschema import Draft202012Validator, FormatChecker

from apps.github_jobs.models import GitHubJob, NotificationOutboxEvent
from apps.github_jobs.notification_outbox import (
    claim_notification,
    finish_notification,
    publish_notifications,
    record_job_failure,
)
from apps.github_jobs.services import run_job

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.mark.parametrize("exhausted", [True, False])
def test_terminal_failure_records_exact_safe_deduplicated_envelope(settings, exhausted):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    job = GitHubJob.objects.create(
        kind="REVOKE_TOKEN",
        attempts=5 if exhausted else 0,
        payload={"client_id": "not-current", "token": "secret"},
    )
    run_job(job.pk)
    job.refresh_from_db()
    assert job.status == "FAILED"
    event = NotificationOutboxEvent.objects.get()
    schema = json.loads(
        (
            Path(__file__).resolve().parents[4]
            / "contracts/events/notification.deadletter.reported.v1.json"
        ).read_text()
    )
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(event.envelope)
    assert event.envelope["data"]["attempts"] == job.attempts
    assert "secret" not in json.dumps(event.envelope)
    with transaction.atomic():
        assert record_job_failure(job).pk == event.pk
    run_job(job.pk)
    assert NotificationOutboxEvent.objects.count() == 1


def test_disabled_and_retryable_failures_do_not_emit(settings):
    settings.NOTIFICATION_REQUESTS_ENABLED = False
    run_job(GitHubJob.objects.create(kind="REVOKE_TOKEN", attempts=5).pk)
    assert not NotificationOutboxEvent.objects.exists()
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    job = GitHubJob.objects.create(kind="REVOKE_TOKEN", payload={"client_id": "matching"})
    settings.INTEGRATION_GITHUB_CLIENT_ID = "matching"
    with patch("infrastructure.github_app.GitHubAppClient", side_effect=RuntimeError()):
        run_job(job.pk)
    job.refresh_from_db()
    assert job.status == "PENDING"
    assert not NotificationOutboxEvent.objects.exists()


def test_failure_status_and_alert_are_atomic(settings):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    job = GitHubJob.objects.create(kind="REVOKE_TOKEN", attempts=5)
    with patch("apps.github_jobs.services.record_job_failure", side_effect=RuntimeError()):
        with pytest.raises(RuntimeError):
            run_job(job.pk)
    job.refresh_from_db()
    assert job.status == "PENDING"
    assert not NotificationOutboxEvent.objects.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("outcome", ["exception", "missing_ack", "broker_error"])
def test_publish_failure_recovers_and_never_creates_recursive_alert(settings, outcome):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    job = GitHubJob.objects.create(kind="REVOKE_TOKEN", attempts=5)
    run_job(job.pk)
    producer = Mock()
    if outcome == "exception":
        producer.produce.side_effect = RuntimeError("secret")
    elif outcome == "broker_error":
        producer.produce.side_effect = lambda *a, **kw: kw["on_delivery"](RuntimeError(), None)
    producer.flush.return_value = 0
    assert publish_notifications(batch_size=1, producer_factory=lambda config: producer) == 0
    event = NotificationOutboxEvent.objects.get()
    assert event.state == "PENDING" and event.last_error_code == "PUBLISH_FAILED"
    assert event.attempts == 1 and event.lease_id is None
    NotificationOutboxEvent.objects.filter(pk=event.pk).update(available_at=timezone.now())
    producer.produce.side_effect = lambda *a, **kw: kw["on_delivery"](None, None)
    assert publish_notifications(batch_size=1, producer_factory=lambda config: producer) == 1
    event.refresh_from_db()
    assert event.state == "PUBLISHED" and event.published_at is not None
    assert NotificationOutboxEvent.objects.count() == 1
    assert producer.produce.call_args.args[0] == settings.NOTIFICATION_REQUESTS_TOPIC


def test_expired_lease_recovers_and_stale_worker_cannot_complete(settings):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    run_job(GitHubJob.objects.create(kind="REVOKE_TOKEN", attempts=5).pk)
    first = claim_notification()
    assert claim_notification() is None
    NotificationOutboxEvent.objects.filter(pk=first.pk).update(
        lease_until=timezone.now() - timedelta(seconds=1)
    )
    second = claim_notification()
    assert second.pk == first.pk and second.lease_id != first.lease_id
    assert finish_notification(event=first, acknowledged=True) == 0
    assert finish_notification(event=second, acknowledged=True) == 1
