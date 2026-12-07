"""Reusable fixtures for student account email delivery tests."""

from datetime import timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from django.utils import timezone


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
