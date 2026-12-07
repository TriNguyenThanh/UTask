"""Durable, bounded operational alerts with ACK-before-completion publishing."""

import json
import time
from datetime import timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5

from billiard.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from apps.github_connections.publisher import build_producer_config, run_database_operation

from .models import NotificationOutboxEvent


def record_job_failure(job):
    if not settings.NOTIFICATION_REQUESTS_ENABLED:
        return None
    if not connection.in_atomic_block or job.status != "FAILED":
        raise RuntimeError("Failure alert must commit with terminal job status")
    failure_id = f"github-job:{job.pk}"
    event_id = uuid5(NAMESPACE_URL, f"utask:integration:deadletter:{failure_id}")
    now = timezone.now()
    envelope = {
        "event_id": str(event_id),
        "event_type": "notification.deadletter.reported",
        "event_version": 1,
        "producer": "integration-service",
        "occurred_at": now.isoformat(),
        "trace_id": str(uuid4()),
        "data": {
            "failure_id": failure_id,
            "error_code": "GITHUB_JOB_FAILED",
            "reference": failure_id,
            "attempts": job.attempts,
        },
    }
    return NotificationOutboxEvent.objects.get_or_create(
        failure_id=failure_id, defaults={"event_id": event_id, "envelope": envelope}
    )[0]


def claim_notification():
    now = timezone.now()
    with transaction.atomic():
        event = (
            NotificationOutboxEvent.objects.filter(available_at__lte=now)
            .filter(Q(state="PENDING") | Q(state="PUBLISHING", lease_until__lte=now))
            .order_by("created_at", "event_id")
            .select_for_update(skip_locked=True)
            .first()
        )
        if event is None:
            return None
        event.state, event.lease_id = "PUBLISHING", uuid4()
        event.lease_until = now + timedelta(seconds=120)
        event.attempts += 1
        event.save(update_fields=["state", "lease_id", "lease_until", "attempts"])
        return event


def finish_notification(*, event, acknowledged):
    now = timezone.now()
    claimed = NotificationOutboxEvent.objects.filter(
        pk=event.pk, state="PUBLISHING", lease_id=event.lease_id, lease_until__gt=now
    )
    values = {"lease_id": None, "lease_until": None}
    if acknowledged:
        values.update(state="PUBLISHED", published_at=now, last_error_code="")
    else:
        values.update(
            state="PENDING",
            last_error_code="PUBLISH_FAILED",
            available_at=now + timedelta(seconds=min(300, 2 ** min(event.attempts, 9))),
        )
    return claimed.update(**values)


def publish_notifications(*, batch_size=100, producer_factory=None):
    if connection.in_atomic_block:
        raise RuntimeError("Notification publishing must run outside business transactions")
    if type(batch_size) is not int or not 1 <= batch_size <= 100:
        raise ValueError("batch_size must be between 1 and 100")
    if not settings.NOTIFICATION_REQUESTS_ENABLED:
        return 0
    if producer_factory is None:
        from confluent_kafka import Producer

        producer_factory = Producer
    config = build_producer_config()
    config["message.timeout.ms"] = 15000
    deadline, published = time.monotonic() + 35, 0
    for _ in range(batch_size):
        if deadline - time.monotonic() <= 10:
            break
        event = run_database_operation(claim_notification, deadline=deadline)
        if event is None:
            break
        delivered = []
        acknowledged = False
        try:
            producer = producer_factory(config)
            producer.produce(
                settings.NOTIFICATION_REQUESTS_TOPIC,
                key=event.failure_id.encode(),
                value=json.dumps(event.envelope, separators=(",", ":")).encode(),
                on_delivery=lambda error, message, result=delivered: result.append(error),
            )
            budget = min(16, deadline - time.monotonic() - 10)
            if budget <= 0:
                raise TimeoutError
            remaining = producer.flush(budget)
            acknowledged = not remaining and bool(delivered) and delivered[0] is None
        except SoftTimeLimitExceeded:
            raise
        except Exception:
            pass  # A failed alert is retried; it never produces another alert.
        completed = run_database_operation(
            finish_notification, deadline=deadline, event=event, acknowledged=acknowledged
        )
        published += completed if acknowledged else 0
    return published
