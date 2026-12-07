"""Durable operational incidents and immutable five-minute email digests."""

import hashlib
import json
from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.db.models import Max, Min
from django.utils import timezone

from notifications.models import DeadLetterDigest, DeadLetterIncident, EmailDelivery, Inbox


def window_start(instant):
    return instant.replace(minute=instant.minute // 5 * 5, second=0, microsecond=0)


@transaction.atomic
def record_incident(source, failure_id, error_code, reference, attempts=0, occurred_at=None):
    now = timezone.now()
    bucket = window_start(now)
    while True:
        group, _ = DeadLetterDigest.objects.get_or_create(
            source=source, error_code=error_code, window_start=bucket
        )
        group = DeadLetterDigest.objects.select_for_update().get(pk=group.pk)
        if group.inbox_id is None:
            break
        # An insertion delayed across the boundary must not enter a frozen digest.
        bucket = max(window_start(timezone.now()), bucket + timedelta(minutes=5))
    row, _ = DeadLetterIncident.objects.get_or_create(
        source=source,
        failure_id=failure_id,
        defaults={
            "error_code": error_code,
            "reference": reference,
            "attempts": attempts,
            "occurred_at": occurred_at or now,
            "received_at": now,
            # Bucket on receipt: a delayed event must not mutate an already sent digest.
            "window_start": bucket,
        },
    )
    return row


def record_local(failure_id, error_code, reference, attempts=0):
    if settings.NOTIFICATION_DEADLETTER_ENABLED:
        return record_incident("notification-service", failure_id, error_code, reference, attempts)
    return None


def build_digests():
    if not settings.NOTIFICATION_DEADLETTER_ENABLED or not settings.NOTIFICATION_OPERATIONS_EMAILS:
        return
    closed = window_start(timezone.now())
    groups = list(
        DeadLetterIncident.objects.filter(digest__isnull=True, window_start__lt=closed)
        .values("source", "error_code", "window_start")
        .distinct()[:100]
    )
    for group in groups:
        with transaction.atomic():
            digest, _ = DeadLetterDigest.objects.get_or_create(**group)
            digest = DeadLetterDigest.objects.select_for_update().get(pk=digest.pk)
            if digest.inbox_id is not None:
                continue
            rows = DeadLetterIncident.objects.filter(**group, digest__isnull=True)
            summary = rows.aggregate(first=Min("occurred_at"), last=Max("occurred_at"))
            count = rows.count()
            if not count:
                continue
            context = {
                "service": group["source"],
                "error_code": group["error_code"],
                "count": count,
                "first_seen": summary["first"].isoformat(),
                "last_seen": summary["last"].isoformat(),
                "references": list(rows.order_by("id").values_list("reference", flat=True)[:20]),
            }
            event_id = uuid4()
            envelope = {
                "event_id": str(event_id),
                "event_type": "notification.deadletter.digest",
                "data": {"template_key": "deadletter_digest", "context": context},
            }
            inbox = Inbox.objects.create(
                source="operations",
                event_id=event_id,
                envelope=envelope,
                fingerprint=hashlib.sha256(
                    json.dumps(envelope, sort_keys=True).encode()
                ).hexdigest(),
                status="processed",
            )
            for email in settings.NOTIFICATION_OPERATIONS_EMAILS:
                EmailDelivery.objects.get_or_create(inbox=inbox, recipient_email=email)
            rows.update(digest=digest)
            digest.inbox = inbox
            digest.save(update_fields=["inbox"])


def cleanup_incidents():
    cutoff = timezone.now() - timedelta(days=90)
    # Pending incidents/digests remain until successfully handed to the delivery queue.
    DeadLetterDigest.objects.filter(window_start__lt=cutoff).exclude(
        inbox__emaildelivery__status__in=["pending", "sending"]
    ).delete()
