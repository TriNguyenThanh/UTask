"""Common Notification envelopes persisted without broker or mail I/O."""

from datetime import timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5

from django.conf import settings
from django.utils import timezone

from apps.messaging.models import OutboxEvent, OutboxProducer


def _emit_account_email(user, template_key, context):
    """Queue account emails that contain no encrypted token or separate password."""
    if not settings.NOTIFICATION_REQUESTS_ENABLED:
        return None
    now, event_id = timezone.now(), uuid4()
    event_type = "notification.email.requested"
    envelope = {
        "event_id": str(event_id),
        "event_type": event_type,
        "event_version": 1,
        "producer": OutboxProducer.IDENTITY,
        "occurred_at": now.isoformat(),
        "trace_id": str(uuid4()),
        "data": {
            "template_key": template_key,
            "template_version": 1,
            "user_id": str(user.pk),
            "email": user.email,
            "expires_at": (now + timedelta(hours=24)).isoformat(),
            "context": context,
            "secret": None,
        },
    }
    return OutboxEvent.objects.create(
        id=event_id,
        topic=settings.NOTIFICATION_REQUESTS_TOPIC,
        producer=OutboxProducer.IDENTITY,
        partition_key=f"notification:{user.pk}",
        aggregate_type="user",
        aggregate_id=str(user.pk),
        event_type=event_type,
        data=envelope,
        created_at=now,
    )


def emit_login_alert(user, *, ip_address, device_name):
    return _emit_account_email(
        user,
        "login_alert",
        {
            "logged_in_at": timezone.now().isoformat(),
            "ip_address": ip_address,
            "device_name": device_name,
        },
    )


def emit_student_account_created(user):
    """Notify only newly provisioned active students using the email-password policy."""
    return _emit_account_email(user, "student_account_created", {})


def emit_deadletter_report(record, *, error_code, attempts):
    """Call only after DLQ ACK, before committing the source record offset."""
    if not settings.NOTIFICATION_REQUESTS_ENABLED:
        return None
    source = f"{record.topic()}:{record.partition()}:{record.offset()}"
    event_id = uuid5(NAMESPACE_URL, f"utask:core:deadletter:{source}")
    failure_id = str(event_id)
    now, event_type = timezone.now(), "notification.deadletter.reported"
    envelope = {
        "event_id": str(event_id),
        "event_type": event_type,
        "event_version": 1,
        "producer": OutboxProducer.CORE,
        "occurred_at": now.isoformat(),
        "trace_id": str(uuid4()),
        "data": {
            "failure_id": failure_id,
            "error_code": error_code,
            "reference": f"kafka-record:{failure_id}",
            "attempts": attempts,
        },
    }
    return OutboxEvent.objects.get_or_create(
        id=event_id,
        defaults={
            "topic": settings.NOTIFICATION_REQUESTS_TOPIC,
            "producer": OutboxProducer.CORE,
            "partition_key": failure_id,
            "aggregate_type": "deadletter",
            "aggregate_id": failure_id,
            "event_type": event_type,
            "data": envelope,
            "created_at": now,
        },
    )[0]
