"""Common mail requests, sensitive-data handling and durable operational digests."""

import base64
import json
from datetime import timedelta
from io import StringIO
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone

from notifications import clients
from notifications.deadletters import build_digests, record_incident, window_start
from notifications.mail import (
    ExpiredEmail,
    PermanentFailure,
    UnknownDelivery,
    requested_content,
    send,
)
from notifications.models import (
    DeadLetterDigest,
    DeadLetterIncident,
    EmailDelivery,
    Inbox,
    Quarantine,
)
from notifications.services import persist, process_inbox, validator
from notifications.tasks import claim, cleanup, deliver
from tests.fixtures.events import event

pytestmark = pytest.mark.django_db


def request_event(template="login_alert", plain=None):
    now = timezone.now()
    data = {
        "template_key": template,
        "template_version": 1,
        "user_id": str(uuid4()),
        "email": "receiver@example.com",
        "expires_at": (now + timedelta(minutes=5)).isoformat(),
        "context": {
            "logged_in_at": now.isoformat(),
            "ip_address": "127.0.0.1",
            "device_name": "Firefox",
        },
        "secret": None,
    }
    envelope = {
        "event_id": str(uuid4()),
        "event_type": "notification.email.requested",
        "event_version": 1,
        "producer": "identity-service",
        "occurred_at": now.isoformat(),
        "trace_id": str(uuid4()),
        "data": data,
    }
    if template != "login_alert":
        data["context"] = {"purpose": "Xác minh thao tác"} if template == "otp" else {}
        aad = json.dumps(
            [
                envelope["event_id"],
                envelope["event_type"],
                data["user_id"],
                data["expires_at"],
                template,
                1,
            ],
            separators=(",", ":"),
        ).encode()
        data["secret"] = {
            "key_id": "k1",
            "expires_at": data["expires_at"],
            "nonce": base64.b64encode(b"n" * 12).decode(),
            "ciphertext": base64.b64encode(
                AESGCM(b"k" * 32).encrypt(
                    b"n" * 12, json.dumps(plain or {"code": "123456"}).encode(), aad
                )
            ).decode(),
        }
    return envelope


def failure_event(source="core-service", **changes):
    return {
        "event_id": str(uuid4()),
        "event_type": "notification.deadletter.reported",
        "event_version": 1,
        "producer": source,
        "occurred_at": timezone.now().isoformat(),
        "trace_id": str(uuid4()),
        "data": {
            "failure_id": str(uuid4()),
            "error_code": "RETRY_EXHAUSTED",
            "reference": "job:example",
            "attempts": 5,
            **changes,
        },
    }


def delivery_for(payload):
    inbox = persist("requests", payload)
    process_inbox(inbox.pk)
    return EmailDelivery.objects.get(inbox=inbox)


def smtp_stub():
    smtp = Mock()
    smtp.__enter__ = Mock(return_value=smtp)
    smtp.__exit__ = Mock(return_value=False)
    smtp.mail.return_value = smtp.rcpt.return_value = smtp.data.return_value = (250, b"ok")
    return smtp


def test_common_request_deduplicates_and_collision_is_quarantined():
    payload = request_event()
    row = delivery_for(payload)
    assert persist("requests", payload).pk == row.inbox_id
    process_inbox(row.inbox_id)
    assert EmailDelivery.objects.count() == 1
    payload["data"]["context"]["device_name"] = "Other"
    persist("requests", payload)
    assert Quarantine.objects.get().reason == "event_id_collision"


@pytest.mark.parametrize(
    "mutation",
    [
        {"producer": "work-service"},
        {"event_version": 2},
        {"data": {"template_key": "../../secret"}},
        {"event_type": "not_supported"},
    ],
)
def test_invalid_requests_never_enter_inbox(mutation):
    assert persist("requests", {**request_event(), **mutation}) is None
    assert not Inbox.objects.exists()
    assert Quarantine.objects.count() == 1


@override_settings(NOTIFICATION_MAIL_KEYS={"k1": base64.b64encode(b"k" * 32).decode()})
def test_otp_decrypts_only_at_delivery_and_secret_is_redacted():
    row = delivery_for(request_event("otp"))
    assert "123456" not in json.dumps(row.inbox.envelope)
    smtp = smtp_stub()
    with (
        patch(
            "notifications.mail.clients.contact",
            return_value={"email": "receiver@example.com", "account_status": "ACTIVE"},
        ),
        patch("notifications.mail.smtplib.SMTP", return_value=smtp),
    ):
        deliver(claim())
    row.refresh_from_db()
    row.inbox.refresh_from_db()
    assert row.status == "accepted_by_smtp"
    assert row.inbox.envelope["data"]["secret"] is None
    assert b"123456" in smtp.data.call_args.args[0]
    with pytest.raises(CommandError):
        call_command("replay_notifications", str(row.pk), email=True)


@override_settings(NOTIFICATION_MAIL_KEYS={"k1": base64.b64encode(b"k" * 32).decode()})
def test_otp_ciphertext_cannot_be_rebound_to_another_template():
    row = delivery_for(request_event("otp"))
    row.inbox.envelope["data"]["template_key"] = "password_reset"
    with pytest.raises(PermanentFailure, match="invalid_secret"):
        requested_content(row.inbox)


@override_settings(NOTIFICATION_MAIL_KEYS={"k1": base64.b64encode(b"k" * 32).decode()})
@pytest.mark.parametrize(
    "template,plain,path",
    [
        ("password_reset", {"uid": "user", "token": "a&b"}, "/auth/reset?uid=user&token=a%26b"),
        ("activation", {"key": "a&b"}, "/auth/activate?key=a%26b"),
        ("student_activation", {"key": "a&b"}, "/auth/activate?key=a%26b"),
    ],
)
def test_account_requests_render_correct_links(template, plain, path):
    row = delivery_for(request_event(template, plain))
    key, context = requested_content(row.inbox)
    assert key == template
    assert context["url"].endswith(path)
    assert context["title"] and context["body"]


def test_expired_common_mail_cannot_send_or_replay():
    row = delivery_for(request_event())
    row.inbox.envelope["data"]["expires_at"] = (timezone.now() - timedelta(seconds=1)).isoformat()
    row.inbox.save()
    with pytest.raises(ExpiredEmail):
        requested_content(row.inbox)
    row.status = "failed"
    row.save()
    with pytest.raises(CommandError):
        call_command("replay_notifications", str(row.pk), email=True)


def test_account_email_change_prevents_sending_common_request():
    row = delivery_for(request_event())
    with (
        patch(
            "notifications.mail.clients.contact",
            return_value={"email": "different@example.com", "account_status": "ACTIVE"},
        ),
        pytest.raises(PermanentFailure, match="recipient_email_changed"),
    ):
        send(row, lambda: None)


@override_settings(NOTIFICATION_MAIL_KEYS={"k1": base64.b64encode(b"k" * 32).decode()})
def test_cleanup_removes_expired_common_request_secrets():
    row = delivery_for(request_event("otp"))
    row.inbox.envelope["data"]["expires_at"] = (timezone.now() - timedelta(seconds=1)).isoformat()
    row.inbox.save()
    cleanup()
    row.inbox.refresh_from_db()
    assert row.inbox.envelope["data"]["secret"] is None


@pytest.mark.parametrize(
    "source", ["core-service", "integration-service", "notification-service", "ai-service"]
)
def test_deadletter_contract_is_extensible_without_ai_producer(source):
    payload = failure_event(source)
    validator(payload["event_type"]).validate(payload)
    inbox = persist("requests", payload)
    process_inbox(inbox.pk)
    payload["event_id"] = str(uuid4())
    process_inbox(persist("requests", payload).pk)
    assert DeadLetterIncident.objects.count() == 1
    assert not EmailDelivery.objects.exists()


@override_settings(
    NOTIFICATION_DEADLETTER_ENABLED=True, NOTIFICATION_OPERATIONS_EMAILS=["ops@example.com"]
)
def test_closed_windows_build_one_digest_and_late_events_use_next_window():
    old = timezone.now() - timedelta(minutes=10)
    with patch("notifications.deadletters.timezone.now", return_value=old):
        first = record_incident("core-service", "one", "FAILED", "job:one")
        record_incident("core-service", "two", "FAILED", "job:two")
        record_incident("integration-service", "three", "FAILED", "job:three")
    build_digests()
    build_digests()
    assert DeadLetterDigest.objects.count() == EmailDelivery.objects.count() == 2
    first.refresh_from_db()
    assert first.digest.inbox.envelope["data"]["context"]["count"] == 2
    record_incident("core-service", "late", "FAILED", "job:late", occurred_at=old)
    build_digests()
    assert DeadLetterIncident.objects.get(failure_id="late").digest_id is None
    assert DeadLetterIncident.objects.get(failure_id="late").window_start == window_start(
        timezone.now()
    )


@override_settings(
    NOTIFICATION_DEADLETTER_ENABLED=True, NOTIFICATION_OPERATIONS_EMAILS=["ops@example.com"]
)
def test_alert_failure_does_not_create_another_incident():
    with patch(
        "notifications.deadletters.timezone.now",
        return_value=timezone.now() - timedelta(minutes=10),
    ):
        record_incident("core-service", "original", "FAILED", "job:one")
    build_digests()
    row = claim()
    with patch(
        "notifications.tasks.send", side_effect=PermanentFailure("smtp_permanent_rejection")
    ):
        deliver(row)
    assert DeadLetterIncident.objects.count() == 1
    row.refresh_from_db()
    assert row.status == "failed"


@override_settings(
    NOTIFICATION_DEADLETTER_ENABLED=True,
    NOTIFICATION_OPERATIONS_EMAILS=["ops@example.com"],
    NOTIFICATION_MAIL_KEYS={"k1": base64.b64encode(b"k" * 32).decode()},
)
def test_delivery_failures_and_retry_exhaustion_do_not_record_incidents():
    permanent_row = delivery_for(request_event("otp"))
    with patch(
        "notifications.tasks.send", side_effect=PermanentFailure("smtp_permanent_rejection")
    ):
        deliver(claim())
    permanent_row.refresh_from_db()
    permanent_row.inbox.refresh_from_db()
    assert permanent_row.status == "failed"
    assert permanent_row.inbox.envelope["data"]["secret"] is None

    exhausted_row = delivery_for(request_event("otp"))
    EmailDelivery.objects.filter(pk=exhausted_row.pk).update(attempts=5)
    assert claim() is None
    exhausted_row.refresh_from_db()
    exhausted_row.inbox.refresh_from_db()
    assert exhausted_row.status == "failed"
    assert exhausted_row.inbox.envelope["data"]["secret"] is None

    expired_lease_row = delivery_for(request_event("otp"))
    EmailDelivery.objects.filter(pk=expired_lease_row.pk).update(
        status="sending",
        lease_until=timezone.now() - timedelta(minutes=1),
        smtp_started=True,
    )
    assert claim() is None
    expired_lease_row.refresh_from_db()
    expired_lease_row.inbox.refresh_from_db()
    assert expired_lease_row.status == "delivery_unknown"
    assert expired_lease_row.inbox.envelope["data"]["secret"] is None

    with patch(
        "notifications.deadletters.timezone.now",
        return_value=timezone.now() + timedelta(minutes=10),
    ):
        build_digests()
    assert not DeadLetterIncident.objects.exists()
    assert not DeadLetterDigest.objects.exists()
    assert EmailDelivery.objects.count() == 3


@override_settings(
    NOTIFICATION_DEADLETTER_ENABLED=True, NOTIFICATION_OPERATIONS_EMAILS=["ops@example.com"]
)
def test_smtp_unknown_does_not_automatically_retry_or_record_incident():
    row = delivery_for(request_event())
    with patch("notifications.tasks.send", side_effect=UnknownDelivery):
        deliver(claim())
    assert claim() is None
    row.refresh_from_db()
    assert row.status == "delivery_unknown"
    assert not DeadLetterIncident.objects.exists()


@override_settings(
    NOTIFICATION_DEADLETTER_ENABLED=True, NOTIFICATION_OPERATIONS_EMAILS=["ops@example.com"]
)
def test_inbox_dependency_exhaustion_still_records_incident():
    inbox = persist("work", event())
    with patch("notifications.services.clients.resolve", side_effect=clients.DependencyUnavailable):
        for _ in range(5):
            Inbox.objects.filter(pk=inbox.pk).update(next_attempt=timezone.now())
            process_inbox(inbox.pk)
    inbox.refresh_from_db()
    assert inbox.status == "failed"
    incident = DeadLetterIncident.objects.get()
    assert incident.failure_id == f"inbox:{inbox.pk}"
    assert incident.error_code == "dependency_unavailable"


@override_settings(NOTIFICATION_DEADLETTER_ENABLED=True)
def test_quarantine_alert_is_durable_without_storing_untrusted_payload():
    persist("requests", {"event_id": "bad", "password": "never-store-me"})
    assert DeadLetterIncident.objects.get().error_code == "invalid_envelope"
    assert "never-store-me" not in str(DeadLetterIncident.objects.values().get())
    assert not Inbox.objects.exists()


def test_operations_recipient_constraints_preserve_legacy_uniqueness():
    inbox = persist("requests", request_event())
    with pytest.raises(IntegrityError), transaction.atomic():
        EmailDelivery.objects.create(inbox=inbox)
    with pytest.raises(IntegrityError), transaction.atomic():
        EmailDelivery.objects.create(
            inbox=inbox, user_id=uuid4(), recipient_email="ops@example.com"
        )
    EmailDelivery.objects.create(inbox=inbox, recipient_email="ops@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        EmailDelivery.objects.create(inbox=inbox, recipient_email="ops@example.com")


def test_status_can_include_deadletter_counts_without_payloads():
    record_incident("core-service", "secret-reference", "FAILED", "job:one")
    output = StringIO()
    call_command("notification_status", include_deadletters=True, stdout=output)
    assert json.loads(output.getvalue())["deadletters"]["pending_count"] == 1
    assert "secret-reference" not in output.getvalue()


@override_settings(
    NOTIFICATION_DEADLETTER_ENABLED=True, NOTIFICATION_OPERATIONS_EMAILS=["ops@example.com"]
)
def test_incident_with_old_receipt_after_digest_closes_moves_to_open_window():
    old = timezone.now() - timedelta(minutes=10)
    with patch("notifications.deadletters.timezone.now", return_value=old):
        record_incident("core-service", "first", "FAILED", "job:first")
    build_digests()
    # Scheduling pause before the group lock: captured receipt predates finalization.
    with patch("notifications.deadletters.timezone.now", side_effect=[old, timezone.now()]):
        late = record_incident("core-service", "late-transaction", "FAILED", "job:late")
    assert late.window_start > window_start(old)
    with patch(
        "notifications.deadletters.timezone.now",
        return_value=late.window_start + timedelta(minutes=6),
    ):
        build_digests()
    late.refresh_from_db()
    assert late.digest_id is not None
    assert EmailDelivery.objects.count() == 2


@pytest.mark.parametrize("reference", ["", "   ", "\nsecret"])
def test_blank_or_unsafe_deadletter_reference_is_quarantined(reference):
    assert persist("requests", failure_event(reference=reference)) is None
    assert not DeadLetterIncident.objects.exists()


def test_new_bundled_request_schemas_match_canonical():
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    for name in ["notification.email.requested", "notification.deadletter.reported"]:
        assert json.loads(
            (root / "contracts/events" / (name + ".v1.json")).read_text()
        ) == json.loads(
            (
                Path(__file__).resolve().parents[1] / "notifications/schemas" / (name + ".v1.json")
            ).read_text()
        )


@pytest.mark.django_db(transaction=True)
@override_settings(
    NOTIFICATION_DEADLETTER_ENABLED=True, NOTIFICATION_OPERATIONS_EMAILS=["ops@example.com"]
)
def test_postgres_concurrent_digest_workers_create_one_delivery():
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections, connection

    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL digest row lock test")
    with patch(
        "notifications.deadletters.timezone.now",
        return_value=timezone.now() - timedelta(minutes=10),
    ):
        record_incident("core-service", "concurrent", "FAILED", "job:concurrent")

    def worker():
        close_old_connections()
        try:
            build_digests()
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: worker(), range(2)))
    assert EmailDelivery.objects.count() == 1
    assert DeadLetterIncident.objects.get().digest_id is not None
