"""Source offsets advance only after acknowledged DLQ and durable safe alert."""

import json
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from django.db import transaction
from jsonschema import Draft202012Validator, FormatChecker

from apps.integrations.consumer import process_integration_record
from apps.messaging.models import OutboxEvent
from apps.messaging.services.notification_requests import emit_deadletter_report
from apps.messaging.services.publisher import drain_outbox

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.fixture
def record():
    return Mock(
        **{
            "topic.return_value": "utask.integration.events",
            "partition.return_value": 2,
            "offset.return_value": 99,
            "value.return_value": b"secret malformed payload",
        }
    )


def test_dlq_ack_then_safe_durable_report_then_commit_and_dedupes(settings, record):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    consumer, dlq = Mock(), Mock()
    dlq.publish.side_effect = lambda *a, **kw: None if not OutboxEvent.objects.exists() else None
    consumer.commit.side_effect = lambda **kw: (
        None
        if OutboxEvent.objects.filter(event_type="notification.deadletter.reported").exists()
        else pytest.fail("committed before alert")
    )
    process_integration_record(record, consumer, dlq=dlq)
    event = OutboxEvent.objects.get()
    schema = json.loads(
        (
            Path(__file__).resolve().parents[4]
            / "contracts/events/notification.deadletter.reported.v1.json"
        ).read_text()
    )
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(event.data)
    assert "secret" not in json.dumps(event.data)
    assert event.stream_sequence is None and event.producer == "core-service"
    process_integration_record(record, consumer, dlq=dlq)
    assert OutboxEvent.objects.count() == 1
    assert dlq.publish.call_count == consumer.commit.call_count == 2


def test_dlq_failure_and_alert_failure_prevent_offset_commit(settings, record):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    consumer, dlq = Mock(), Mock()
    dlq.publish.side_effect = RuntimeError()
    with pytest.raises(RuntimeError):
        process_integration_record(record, consumer, dlq=dlq)
    consumer.commit.assert_not_called()
    assert not OutboxEvent.objects.exists()
    dlq.publish.side_effect = None
    with patch("apps.integrations.consumer.emit_deadletter_report", side_effect=RuntimeError()):
        with pytest.raises(RuntimeError):
            process_integration_record(record, consumer, dlq=dlq)
    consumer.commit.assert_not_called()


def test_deadletter_record_transaction_rollback(settings, record):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    with pytest.raises(RuntimeError), transaction.atomic():
        emit_deadletter_report(record, error_code="RETRY_EXHAUSTED", attempts=5)
        raise RuntimeError()
    assert not OutboxEvent.objects.exists()


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_common_request_publish_failure_recovers_without_recursive_alert(settings, record):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    event = emit_deadletter_report(record, error_code="RETRY_EXHAUSTED", attempts=5)
    publisher = Mock()
    publisher.publish.side_effect = RuntimeError("private broker data")
    assert drain_outbox(publisher=publisher, batch_size=1) == 0
    event.refresh_from_db()
    assert event.retry_count == 1 and event.published_at is None
    assert event.last_error == "RuntimeError"
    assert OutboxEvent.objects.count() == 1
    OutboxEvent.objects.filter(pk=event.pk).update(next_attempt_at=None)
    publisher.publish.side_effect = None
    assert drain_outbox(publisher=publisher, batch_size=1) == 1
    event.refresh_from_db()
    assert event.published_at is not None


def test_consumer_retry_exhaustion_records_alert_before_offset_commit(settings, record):
    from apps.messaging.management.commands.consume_integration import Command

    settings.NOTIFICATION_REQUESTS_ENABLED = True
    consumer, dlq = Mock(), Mock()
    record.error.return_value = None
    consumer.poll.side_effect = [record, KeyboardInterrupt()]

    def commit_after_alert(**kwargs):
        event = OutboxEvent.objects.get(event_type="notification.deadletter.reported")
        assert event.data["data"]["error_code"] == "RETRY_EXHAUSTED"
        assert event.data["data"]["attempts"] == 5
        dlq.publish.assert_called_once()

    consumer.commit.side_effect = commit_after_alert
    with (
        patch(
            "apps.messaging.management.commands.consume_integration.Consumer", return_value=consumer
        ),
        patch(
            "apps.messaging.management.commands.consume_integration.DeadLetterPublisher",
            return_value=dlq,
        ),
        patch("apps.messaging.management.commands.consume_integration.time.sleep"),
        patch("apps.integrations.consumer.process_integration_record", side_effect=RuntimeError()),
    ):
        Command().handle()
    consumer.commit.assert_called_once_with(message=record, asynchronous=False)
    consumer.close.assert_called_once()
