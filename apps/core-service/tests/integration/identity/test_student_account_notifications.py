"""Student account emails commit once with provisioning, independently of SMTP."""

import json
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from jsonschema import Draft202012Validator, FormatChecker
from rest_framework.test import APIClient

from apps.accounts.models import AccountStatus, User
from apps.accounts.services.provisioning import provision_students
from apps.courses.models import ClassSection, ClassTeacher, Course, Enrollment
from apps.messaging.models import IdempotencyRecord, OutboxEvent, OutboxProducer

pytestmark = [pytest.mark.integration, pytest.mark.django_db]


@pytest.mark.parametrize("student_count", [1, 2])
def test_teacher_add_students_queues_account_emails_once(settings, make_user, student_count):
    settings.IDENTITY_REQUIRE_EMAIL_ACTIVATION = False
    settings.NOTIFICATION_REQUESTS_ENABLED = False
    teacher = make_user(roles=("TEACHER",))
    client = APIClient()
    teacher_login = client.post(
        "/api/auth/login",
        {"email": teacher.email, "password": "StrongPass123!"},
        format="json",
        secure=True,
    )
    assert teacher_login.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {teacher_login.json()['data']['access']}")
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    today = timezone.localdate()
    course = Course.objects.create(code="CS101", name="Lập trình", created_by_id=teacher.pk)
    section = ClassSection.objects.create(
        course=course,
        code="CS101-01",
        name="Lớp lập trình",
        term="2026-HK1",
        starts_on=today,
        ends_on=today + timedelta(days=90),
    )
    ClassTeacher.objects.create(class_section=section, user_id=teacher.pk, role="PRIMARY")
    url = f"/api/classroom/classes/{section.pk}/students/"
    payload = {
        "students": [
            {"row_number": index + 1, "email": f" Student{index}@Example.edu.vn "}
            for index in range(student_count)
        ]
    }
    key = str(uuid4())
    response = client.post(url, payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
    assert response.status_code == 200
    assert response.json()["message"] == "Đã xử lý danh sách sinh viên và kết quả ghi danh."
    assert response.json()["data"]["summary"]["created_accounts"] == student_count
    assert Enrollment.objects.filter(class_section=section).count() == student_count
    events = OutboxEvent.objects.filter(event_type="notification.email.requested")
    assert events.count() == student_count
    schema = json.loads(
        (
            Path(__file__).resolve().parents[5]
            / "contracts/events/notification.email.requested.v1.json"
        ).read_text()
    )
    for event in events:
        Draft202012Validator(schema, format_checker=FormatChecker()).validate(event.data)
        user = User.objects.get(pk=event.aggregate_id)
        assert user.check_password(user.email)
        assert user.account_status == AccountStatus.ACTIVE
        assert event.producer == OutboxProducer.IDENTITY
        assert event.topic == settings.NOTIFICATION_REQUESTS_TOPIC
        assert event.data["data"] == {
            "template_key": "student_account_created",
            "template_version": 1,
            "user_id": str(user.pk),
            "email": user.email,
            "expires_at": event.data["data"]["expires_at"],
            "context": {},
            "secret": None,
        }
        assert parse_datetime(event.data["data"]["expires_at"]) - parse_datetime(
            event.data["occurred_at"]
        ) == timedelta(hours=24)

    # A lost response replay and a fresh request for existing users send no additional mail.
    replay = client.post(url, payload, format="json", HTTP_IDEMPOTENCY_KEY=key)
    assert replay.status_code == 200
    assert replay.json()["data"] == response.json()["data"]
    existing = client.post(url, payload, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
    assert existing.status_code == 200
    assert existing.json()["data"]["summary"]["created_accounts"] == 0
    assert events.count() == student_count

    # Exercise actual framework validation and a business error without claiming mail delivery.
    invalid = client.post(url, {"students": []}, format="json", HTTP_IDEMPOTENCY_KEY=str(uuid4()))
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"
    assert invalid.json()["message"] == "Dữ liệu đầu vào không hợp lệ."
    assert invalid.json()["error"]["details"]
    for detail in invalid.json()["error"]["details"]:
        assert detail["field"] == "students"
        assert not detail["issue"].isascii()
    missing_key = client.post(url, payload, format="json")
    assert missing_key.status_code == 400
    assert missing_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert missing_key.json()["message"] == "Yêu cầu thiếu khóa chống trùng lặp (Idempotency-Key)."
    assert events.count() == student_count

    login = APIClient().post(
        "/api/auth/login",
        {"email": "student0@example.edu.vn", "password": "student0@example.edu.vn"},
        format="json",
        secure=True,
    )
    assert login.status_code == 200


def test_disabled_notifications_preserve_student_account_creation(settings, make_user):
    settings.IDENTITY_REQUIRE_EMAIL_ACTIVATION = False
    settings.NOTIFICATION_REQUESTS_ENABLED = False
    teacher = make_user(roles=("TEACHER",))
    status, body = provision_students(
        teacher, [{"row_number": 1, "email": "student@example.edu.vn"}], str(uuid4())
    )
    assert status == 201
    assert body["data"]["summary"]["created_accounts"] == 1
    assert not OutboxEvent.objects.filter(event_type="notification.email.requested").exists()


def test_pending_student_receives_activation_event_without_account_email(settings, make_user):
    settings.IDENTITY_REQUIRE_EMAIL_ACTIVATION = True
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    teacher = make_user(roles=("TEACHER",))
    rows = [{"row_number": 1, "email": "student@example.edu.vn"}]
    key = str(uuid4())
    provision_students(teacher, rows, key)
    provision_students(teacher, rows, key)
    user = User.objects.get(email=rows[0]["email"])
    assert user.account_status == AccountStatus.PENDING_ACTIVATION
    assert not user.has_usable_password()
    assert OutboxEvent.objects.filter(event_type="identity.student.imported").count() == 1
    assert not OutboxEvent.objects.filter(event_type="notification.email.requested").exists()


def test_failed_provisioning_rolls_back_account_and_email(settings, make_user):
    settings.IDENTITY_REQUIRE_EMAIL_ACTIVATION = False
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    teacher = make_user(roles=("TEACHER",))
    with (
        patch(
            "apps.accounts.services.provisioning.record_account_audit",
            side_effect=RuntimeError("test audit failure"),
        ),
        pytest.raises(RuntimeError, match="test audit failure"),
    ):
        provision_students(
            teacher, [{"row_number": 1, "email": "student@example.edu.vn"}], str(uuid4())
        )
    assert not User.objects.filter(email="student@example.edu.vn").exists()
    assert not OutboxEvent.objects.exists()
    assert not IdempotencyRecord.objects.exists()


def test_mixed_import_notifies_only_new_accounts(settings, make_user):
    settings.IDENTITY_REQUIRE_EMAIL_ACTIVATION = False
    settings.NOTIFICATION_REQUESTS_ENABLED = True
    teacher = make_user(roles=("TEACHER",))
    existing = make_user(email="existing@example.edu.vn")
    status, body = provision_students(
        teacher,
        [
            {"row_number": 1, "email": "new@example.edu.vn"},
            {"row_number": 2, "email": existing.email},
            {"row_number": 3, "email": teacher.email},
            {"row_number": 4, "email": "invalid-email"},
        ],
        str(uuid4()),
    )
    assert status == 201
    assert [row["account_result"] for row in body["data"]["results"]] == [
        "CREATED",
        "EXISTING",
        "FLAGGED",
        "FAILED",
    ]
    assert existing.check_password("StrongPass123!")
    event = OutboxEvent.objects.get(event_type="notification.email.requested")
    assert event.data["data"]["email"] == "new@example.edu.vn"
