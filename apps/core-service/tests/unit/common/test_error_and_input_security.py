"""Unit security tests for input sanitization and error redaction (SEC-04, SEC-05)."""

from __future__ import annotations

import io
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import DatabaseError
from django.http.request import RequestDataTooBig
from rest_framework import serializers
from rest_framework.exceptions import ParseError

from common.exception_handler import core_exception_handler, format_validation_issue
from common.parsers import StrictJSONParser
from common.serializers import StrictInputSerializer

pytestmark = pytest.mark.unit


class _SampleStrictInput(StrictInputSerializer):
    full_name = serializers.CharField(max_length=100)


@pytest.mark.case_id("TC_SEC04_006")
@pytest.mark.parametrize(
    "extra_field",
    [
        {"roles": ["SYSTEM_ADMIN"]},
        {"is_superuser": True},
        {"status": "CONFIRMED"},
        {"uploaded_by_user_id": "00000000-0000-4000-8000-000000000099"},
    ],
)
def test_strict_input_serializer_rejects_mass_assignment_fields(extra_field: dict):
    serializer = _SampleStrictInput(data={"full_name": "Sinh Vien", **extra_field})
    assert not serializer.is_valid()
    field_name = next(iter(extra_field))
    assert field_name in serializer.errors


@pytest.mark.case_id("TC_SEC04_008")
def test_strict_json_parser_rejects_malformed_and_excessively_nested_json():
    parser = StrictJSONParser()
    malformed = io.BytesIO(b'{"broken": [1, 2')
    with pytest.raises(ParseError):
        parser.parse(malformed)

    deep = b"[" * 105 + b"1" + b"]" * 105
    with pytest.raises(ParseError):
        parser.parse(io.BytesIO(deep))


@pytest.mark.case_id("TC_SEC05_006")
@pytest.mark.parametrize(
    "exc",
    [
        DatabaseError("SELECT * FROM identity_users WHERE password_hash = 'secret'"),
        RuntimeError("/app/apps/core-service/common/secret_internal_module.py boom"),
    ],
)
def test_core_exception_handler_hides_sql_and_stack_traces_on_500(exc: Exception):
    request = SimpleNamespace(method="GET", path="/api/work/projects/", headers={})
    response = core_exception_handler(exc, {"request": request})
    assert response.status_code == 500
    body = response.data
    assert body["success"] is False
    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    serialized = str(body)
    for leaked in ("SELECT", "identity_users", "Traceback", ".py", "secret_internal_module"):
        assert leaked not in serialized


@pytest.mark.case_id("TC_SEC05_007")
@pytest.mark.parametrize(
    "raw_issue",
    [
        "Bad input <script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
        "Value > allowed",
        "Value < minimum",
    ],
)
def test_format_validation_issue_strips_raw_html_angle_brackets(raw_issue: str):
    cleaned = format_validation_issue(raw_issue)
    assert "<" not in cleaned
    assert ">" not in cleaned
    assert cleaned == "Giá trị không hợp lệ. Vui lòng kiểm tra lại thông tin."


@pytest.mark.case_id("TC_SEC05_006", "TC_SEC05_007")
@pytest.mark.parametrize(
    ("raw_issue", "expected"),
    [
        ("bad_val is not a valid choice.", "Giá trị được chọn không hợp lệ."),
        ('Expected a list of items but got type "str".', "Dữ liệu phải là danh sách các mục."),
        (
            'Expected a dictionary of items but got type "list".',
            "Dữ liệu phải là đối tượng thuộc tính.",
        ),
        (
            "Ensure this field has at least 8 characters.",
            "Trường này phải có ít nhất 8 ký tự.",
        ),
        (
            "Date has wrong format. Use one of these formats instead: YYYY-MM-DD.",
            "Định dạng ngày không hợp lệ.",
        ),
        (
            "Datetime has wrong format. Use one of these formats instead: YYYY-MM-DDThh:mm.",
            "Định dạng ngày giờ không hợp lệ.",
        ),
    ],
)
def test_format_validation_issue_translates_drf_messages_without_leaking_english_internals(
    raw_issue: str, expected: str
):
    assert format_validation_issue(raw_issue) == expected


@pytest.mark.case_id("TC_SEC05_006", "TC_SEC05_007")
def test_core_exception_handler_normalizes_parse_and_django_validation_errors():
    request = SimpleNamespace(method="POST", path="/api/work/tasks/", headers={})

    parse_resp = core_exception_handler(
        ParseError("Malformed JSON at line 1"), {"request": request}
    )
    assert parse_resp.status_code == 400
    assert parse_resp.data["error"]["code"] == "VALIDATION_ERROR"
    assert parse_resp.data["error"]["details"] == [
        {"issue": "Không thể đọc nội dung yêu cầu. Hãy kiểm tra định dạng dữ liệu."}
    ]

    vn_parse_resp = core_exception_handler(
        ParseError("Dữ liệu JSON bị hỏng."), {"request": request}
    )
    assert vn_parse_resp.status_code == 400
    assert vn_parse_resp.data["error"]["details"] == [{"issue": "Dữ liệu JSON bị hỏng."}]

    field_resp = core_exception_handler(
        DjangoValidationError({"email": ["Ensure this field has at least 5 characters."]}),
        {"request": request},
    )
    assert field_resp.status_code == 400
    assert field_resp.data["error"]["code"] == "VALIDATION_ERROR"
    assert field_resp.data["error"]["details"] == [
        {"issue": "Trường này phải có ít nhất 5 ký tự.", "field": "email"}
    ]

    list_resp = core_exception_handler(
        DjangoValidationError(["Giá trị không hợp lệ"]), {"request": request}
    )
    assert list_resp.status_code == 400
    assert list_resp.data["error"]["code"] == "VALIDATION_ERROR"

    too_big_resp = core_exception_handler(
        RequestDataTooBig("Payload too big"), {"request": request}
    )
    assert too_big_resp.status_code == 400
    assert too_big_resp.data["error"]["code"] == "VALIDATION_ERROR"
