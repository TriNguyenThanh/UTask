"""Reusable fixtures for Notification email delivery and Kafka consumption tests."""

from datetime import timedelta
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from django.utils import timezone


@pytest.fixture
def kafka_consumer_runtime(settings, monkeypatch, request):
    """Isolate Kafka while exercising the real consumer command and its lifecycle."""
    from notifications.management.commands import consume_notifications

    stop = Event()
    consumers = {}
    for source in consume_notifications.SOURCES:
        setattr(settings, "NOTIFICATION_" + source.upper() + "_ENABLED", True)
        setattr(settings, "NOTIFICATION_" + source.upper() + "_KAFKA_GROUP", source + "-group")
        setattr(settings, "KAFKA_" + source.upper() + "_TOPIC", source + ".events")
        consumers[source] = Mock()
        consumers[source].poll.return_value = None

    def create_consumer(config):
        return consumers[config["group.id"].removesuffix("-group")]

    factory = Mock(side_effect=create_consumer)
    monkeypatch.setattr("confluent_kafka.Consumer", factory)
    monkeypatch.setattr(consume_notifications, "Event", lambda: stop)
    if request.node.get_closest_marker("django_db") is None:
        monkeypatch.setattr(consume_notifications, "close_old_connections", Mock())
    return SimpleNamespace(stop=stop, consumers=consumers, factory=factory)


@pytest.fixture
def student_account_event():
    now = timezone.now()
    return {
        "event_id": str(uuid4()),
        "event_type": "notification.email.requested",
        "event_version": 1,
        "producer": "identity-service",
        "occurred_at": now.isoformat(),
        "trace_id": str(uuid4()),
        "data": {
            "template_key": "student_account_created",
            "template_version": 1,
            "user_id": str(uuid4()),
            "email": "student@example.test",
            "expires_at": (now + timedelta(hours=24)).isoformat(),
            "context": {},
            "secret": None,
        },
    }


@pytest.fixture
def student_account_smtp():
    transport = Mock()
    transport.__enter__ = Mock(return_value=transport)
    transport.__exit__ = Mock(return_value=False)
    transport.mail.return_value = transport.rcpt.return_value = (250, b"ok")
    transport.data.return_value = (250, b"ok")
    with patch("notifications.mail.smtplib.SMTP", return_value=transport):
        yield transport
