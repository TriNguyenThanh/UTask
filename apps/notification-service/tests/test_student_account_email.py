"""Student account mail contract and delivery through the Notification pipeline."""

import json
from copy import deepcopy
from datetime import timedelta
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone
from django.utils.safestring import mark_safe
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

from notifications.mail_templates import render_email
from notifications.models import EmailDelivery, Inbox, Quarantine
from notifications.services import persist, process_inbox
from notifications.tasks import claim, deliver

pytestmark = pytest.mark.django_db


def test_account_request_schemas_accept_only_null_secret_and_empty_context(student_account_event):
    root = Path(__file__).resolve().parents[3]
    canonical = json.loads(
        (root / "contracts/events/notification.email.requested.v1.json").read_text()
    )
    bundled = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "notifications/schemas/notification.email.requested.v1.json"
        ).read_text()
    )
    assert canonical == bundled
    validator = Draft202012Validator(canonical, format_checker=FormatChecker())
    validator.validate(student_account_event)
    mutations = [
        ("context", {"url": "https://attacker.example/login"}),
        ("context", {"password": "arbitrary"}),
        ("context", None),
        (
            "secret",
            {
                "key_id": "k1",
                "expires_at": student_account_event["data"]["expires_at"],
                "nonce": "bm5ubm5ubm5ubm5u",
                "ciphertext": "a" * 24,
            },
        ),
        ("template_version", 2),
    ]
    for field, value in mutations:
        invalid = deepcopy(student_account_event)
        invalid["data"][field] = value
        with pytest.raises(ValidationError):
            validator.validate(invalid)
        assert persist("requests", invalid) is None
    assert not Inbox.objects.exists()
    assert Quarantine.objects.count() == len(mutations)


@override_settings(NOTIFICATION_FRONTEND_URL="https://utask.example/")
def test_student_account_delivery_contains_credentials_and_deduplicates(
    student_account_event, student_account_smtp
):
    inbox = persist("requests", student_account_event)
    process_inbox(inbox.pk)
    contact = {"email": student_account_event["data"]["email"], "account_status": "ACTIVE"}
    with (
        patch("notifications.mail.clients.contact", return_value=contact),
        patch("notifications.mail.decrypt_request", side_effect=AssertionError("No secret")),
    ):
        deliver(claim())
        assert persist("requests", student_account_event).pk == inbox.pk
        process_inbox(inbox.pk)
        assert claim() is None
    assert EmailDelivery.objects.count() == 1
    assert EmailDelivery.objects.get().status == "accepted_by_smtp"
    student_account_smtp.data.assert_called_once()
    message = BytesParser(policy=policy.default).parsebytes(
        student_account_smtp.data.call_args.args[0]
    )
    assert str(message["Subject"]) == "Thông tin tài khoản sinh viên UTask"
    assert str(message["To"]) == contact["email"]
    assert message.is_multipart()
    for subtype in ("plain", "html"):
        content = message.get_body(preferencelist=(subtype,)).get_content()
        assert "Email đăng nhập: student@example.test" in content
        assert "Mật khẩu ban đầu: student@example.test" in content
        assert "https://utask.example/login" in content
        assert "đổi mật khẩu ngay sau lần đăng nhập đầu tiên" in content
        assert "Nếu bạn đã đổi mật khẩu, hãy dùng mật khẩu hiện tại" in content


@pytest.mark.parametrize(
    ("status", "email", "expired", "error", "delivery_status"),
    [
        ("SUSPENDED", "student@example.test", False, "recipient_inactive", "failed"),
        ("PENDING_ACTIVATION", "student@example.test", False, "recipient_inactive", "failed"),
        ("ACTIVE", "changed@example.test", False, "recipient_email_changed", "failed"),
        ("ACTIVE", "student@example.test", True, "secret_expired", "expired"),
    ],
)
def test_student_account_rechecks_recipient_and_expiry_at_delivery(
    student_account_event, student_account_smtp, status, email, expired, error, delivery_status
):
    inbox = persist("requests", student_account_event)
    process_inbox(inbox.pk)
    if expired:
        inbox.envelope["data"]["expires_at"] = (timezone.now() - timedelta(seconds=1)).isoformat()
        inbox.save(update_fields=["envelope"])
    with patch(
        "notifications.mail.clients.contact",
        return_value={"email": email, "account_status": status},
    ):
        deliver(claim())
    row = EmailDelivery.objects.get()
    assert row.status == delivery_status
    assert row.last_error == error
    student_account_smtp.data.assert_not_called()


def test_student_account_template_escapes_email_and_ignores_password_override():
    email = mark_safe('<script>alert("x")</script>@example.test')
    _, text, html = render_email(
        "student_account_created",
        {"email": email, "url": "https://utask.example/login", "password": "injected"},
    )
    assert text.count(email) == 2
    assert "<script>" not in html
    assert html.count("&lt;script&gt;") == 2
    assert "injected" not in text + html


@pytest.mark.parametrize("missing_field", ["email", "url"])
def test_student_account_template_requires_login_details(missing_field):
    context = {"email": "student@example.test", "url": "https://utask.example/login"}
    del context[missing_field]
    with pytest.raises(ValueError, match="invalid_email_context:" + missing_field):
        render_email("student_account_created", context)


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "javascript:alert(1)",
        "//utask.example/login",
        "https://user:password@utask.example/login",
        "https://utask.example:invalid/login",
        "https://utask.example/login\nBcc:attacker@example.test",
    ],
)
def test_student_account_template_rejects_invalid_login_url(url):
    with pytest.raises(ValueError, match="invalid_email_context:url"):
        render_email("student_account_created", {"email": "student@example.test", "url": url})


@pytest.mark.parametrize("status", ["failed", "delivery_unknown"])
def test_student_account_unexpired_replay_preserves_unknown_confirmation(
    student_account_event, status
):
    inbox = persist("requests", student_account_event)
    process_inbox(inbox.pk)
    row = EmailDelivery.objects.get(inbox=inbox)
    row.status = status
    row.attempts = 5
    row.save(update_fields=["status", "attempts"])
    if status == "delivery_unknown":
        with pytest.raises(CommandError, match="confirm-unknown"):
            call_command("replay_notifications", str(row.pk), email=True)
        row.refresh_from_db()
        assert row.status == "delivery_unknown"
        assert row.attempts == 5
    call_command(
        "replay_notifications",
        str(row.pk),
        email=True,
        confirm_unknown=status == "delivery_unknown",
    )
    row.refresh_from_db()
    assert row.status == "pending"
    assert row.attempts == 0
    assert row.next_attempt <= timezone.now()


@pytest.mark.parametrize("status", ["failed", "delivery_unknown"])
def test_student_account_expired_replay_denied_even_with_confirmation(
    student_account_event, status
):
    student_account_event["data"]["expires_at"] = (
        timezone.now() - timedelta(seconds=1)
    ).isoformat()
    inbox = persist("requests", student_account_event)
    process_inbox(inbox.pk)
    row = EmailDelivery.objects.get(inbox=inbox)
    row.status = status
    row.save(update_fields=["status"])
    with pytest.raises(CommandError, match="reissue"):
        call_command("replay_notifications", str(row.pk), email=True, confirm_unknown=True)
    row.refresh_from_db()
    assert row.status == status
