"""Login notifications commit with successful session issuance only."""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from django.utils.dateparse import parse_datetime
from jsonschema import Draft202012Validator, FormatChecker
from rest_framework.test import APIClient

from apps.accounts.models import AuditLog, UserSession
from apps.messaging.models import OutboxEvent

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def test_login_alert_matches_common_contract_and_refresh_does_not_emit(settings, make_user):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    user = make_user()
    client = APIClient()
    response = client.post(
        "/api/auth/login",
        {
            "email": user.email,
            "password": "StrongPass123!",
            "device_name": "Laptop",
        },
        format="json",
        secure=True,
        REMOTE_ADDR="127.0.0.2",
    )
    assert response.status_code == 200
    event = OutboxEvent.objects.get(event_type="notification.email.requested")
    schema = json.loads(
        (
            Path(__file__).resolve().parents[5]
            / "contracts/events/notification.email.requested.v1.json"
        ).read_text()
    )
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(event.data)
    assert event.data["data"]["email"] == user.email
    assert event.data["data"]["context"]["device_name"] == "Laptop"
    assert event.data["data"]["context"]["ip_address"] == "127.0.0.2"
    assert parse_datetime(event.data["data"]["expires_at"]) - parse_datetime(
        event.data["occurred_at"]
    ) == timedelta(hours=24)
    assert event.aggregate_type == "user" and event.aggregate_id == str(user.pk)
    client.cookies.clear()
    refresh = response.cookies["refresh_token"].value
    refreshed = client.post("/api/auth/refresh", {"refresh": refresh}, format="json", secure=True)
    assert refreshed.status_code == 200
    assert OutboxEvent.objects.filter(event_type="notification.email.requested").count() == 1


def test_failed_login_and_disabled_flag_create_no_alert(settings, make_user):
    user = make_user()
    client = APIClient()
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    failed = client.post(
        "/api/auth/login", {"email": user.email, "password": "wrong"}, format="json", secure=True
    )
    assert failed.status_code == 401
    assert not OutboxEvent.objects.filter(event_type="notification.email.requested").exists()
    settings.NOTIFICATION_REQUESTS_ENABLED = False
    success = client.post(
        "/api/auth/login",
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
        secure=True,
    )
    assert success.status_code == 200
    assert not OutboxEvent.objects.filter(event_type="notification.email.requested").exists()


def test_login_outbox_failure_rolls_back_session_and_audit(settings, make_user):
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    user = make_user()
    before_sessions = UserSession.objects.filter(user=user).count()
    before_audit = AuditLog.objects.filter(action="LOGIN_SUCCESS").count()
    with patch(
        "apps.authentication.services.session_service.user_logged_in.send",
        side_effect=RuntimeError("test failure"),
    ):
        response = APIClient().post(
            "/api/auth/login",
            {"email": user.email, "password": "StrongPass123!"},
            format="json",
            secure=True,
        )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert UserSession.objects.filter(user=user).count() == before_sessions
    assert AuditLog.objects.filter(action="LOGIN_SUCCESS").count() == before_audit
    assert not OutboxEvent.objects.filter(event_type="notification.email.requested").exists()
