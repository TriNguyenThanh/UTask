"""Public metadata and error classification at the AI verification boundary."""

import json

import pytest
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIRequestFactory

from common.errors import CoreAPIError
from common.exception_handler import core_exception_handler
from common.serializers import ResponseEnvelopeSerializer
from infrastructure.ai import MAX_ERROR_RESPONSE_BYTES, RemoteChatPlans


class ErrorReply:
    def __init__(self, status, body, retry_after=None):
        self.status_code = status
        self.raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.headers = {"Retry-After": retry_after} if retry_after is not None else {}

    def iter_content(self, chunk_size):
        for offset in range(0, len(self.raw), chunk_size):
            yield self.raw[offset : offset + chunk_size]


def mapped_error(status, body, retry_after=None):
    error_reply = ErrorReply(status, body, retry_after)
    with pytest.raises(CoreAPIError) as caught:
        RemoteChatPlans._raise_http_error(error_reply)
    return caught.value


@pytest.mark.parametrize(
    ("remote_code", "status", "public_code", "public_status"),
    [
        ("CONTEXT_TOO_LARGE", 422, "CONTEXT_TOO_LARGE", 422),
        ("CONTEXT_INVALID", 422, "CONTEXT_INVALID", 502),
        ("CONTEXT_UNAVAILABLE", 422, "CONTEXT_UNAVAILABLE", 503),
        ("AUTH_UNAVAILABLE", 401, "AUTH_UNAVAILABLE", 503),
        ("PLAN_INVALID", 422, "PLAN_INVALID", 422),
        ("WORKFLOW_TIMEOUT", 422, "WORKFLOW_TIMEOUT", 504),
        ("SERVICE_AUTHENTICATION_FAILED", 403, "AI_DEPENDENCY_UNAVAILABLE", 503),
        ("INVALID_INPUT", 422, "VALIDATION_ERROR", 422),
        ("VALIDATION_ERROR", 422, "VALIDATION_ERROR", 422),
    ],
)
def test_known_code_takes_precedence_over_status(remote_code, status, public_code, public_status):
    error = mapped_error(status, {"error": {"code": remote_code, "message": "secret SQL"}})
    assert (error.code, error.status_code) == (public_code, public_status)
    assert "secret" not in error.public_message
    if remote_code == "SERVICE_AUTHENTICATION_FAILED":
        assert error.retryable is False
        assert "đăng nhập" not in error.public_message


@pytest.mark.parametrize("status", [404, 409, 422])
@pytest.mark.parametrize("body", [{"error": {"code": "UNKNOWN"}}, b"not json", []])
def test_unknown_remote_error_does_not_claim_invalid_input_or_missing_plan(status, body):
    error = mapped_error(status, body)
    assert (error.code, error.status_code) == ("AI_DEPENDENCY_UNAVAILABLE", 503)
    assert error.retryable is None


@pytest.mark.parametrize("retryable", [True, False, None, "true", 1])
def test_strict_retryability_and_trace_survive_envelope_serialization(retryable):
    error = mapped_error(
        503,
        {
            "error": {
                "code": "CONTEXT_UNAVAILABLE",
                "retryable": retryable,
                "request_id": "remote-id",
                "details": {"reason": "CONTEXT_UNAVAILABLE"},
            }
        },
        "7",
    )
    request = APIRequestFactory().get("/", HTTP_X_TRACE_ID="core-trace")
    response = core_exception_handler(error, {"request": request})
    public = response.data["error"]
    assert public["reason"] == "CONTEXT_UNAVAILABLE"
    assert public["request_id"] == "core-trace"
    if type(retryable) is bool:
        assert public["retryable"] is retryable
    else:
        assert "retryable" not in public
    assert (response.get("Retry-After") == "7") is (retryable is True)
    assert public["details"] == []
    assert len(response.data) == 5
    assert ResponseEnvelopeSerializer(response.data).data == response.data


@pytest.mark.parametrize("retry_after", ["0", "-1", "1.5", "tomorrow", "99999999999999999999"])
def test_invalid_retry_after_is_not_forwarded(retry_after):
    error = mapped_error(503, {"error": {"retryable": True}}, retry_after)
    assert core_exception_handler(error, {}).get("Retry-After") is None


def test_oversize_and_malformed_metadata_is_discarded_without_leaking_body():
    for body in [
        b"{" * 2000,
        b"x" * (MAX_ERROR_RESPONSE_BYTES + 1),
        {"error": {"code": "UNKNOWN", "reason": "raw SQL secret", "request_id": "bad\ntrace"}},
    ]:
        response = core_exception_handler(mapped_error(422, body), {})
        assert response.data["error"] == {"code": "AI_DEPENDENCY_UNAVAILABLE", "details": []}


def test_other_errors_do_not_gain_metadata_and_false_remains_false():
    for error in [
        CoreAPIError("CONFLICT", "Dữ liệu xung đột.", 409),
        ValidationError({"name": "This field is required."}),
    ]:
        response = core_exception_handler(error, {})
        assert set(response.data["error"]) == {"code", "details"}
        assert ResponseEnvelopeSerializer(response.data).data == response.data
    error = CoreAPIError("CONTEXT_INVALID", "Dữ liệu chưa được xác minh.", 502, retryable=False)
    assert core_exception_handler(error, {}).data["error"]["retryable"] is False


def test_current_request_trace_precedes_gateway_and_remote_id():
    error = CoreAPIError("CONTEXT_INVALID", "Dữ liệu chưa được xác minh.", 502, request_id="remote")
    request = APIRequestFactory().get("/", HTTP_X_REQUEST_ID="gateway")
    request.trace_id = "current-trace"
    assert (
        core_exception_handler(error, {"request": request}).data["error"]["request_id"]
        == "current-trace"
    )
    assert core_exception_handler(error, {}).data["error"]["request_id"] == "remote"


@pytest.mark.parametrize("status", [401, 403])
def test_legacy_auth_status_fails_closed_even_with_malformed_body(status):
    error = mapped_error(status, b"not json")
    assert error.status_code == status
    assert error.code in {"AUTHENTICATION_REQUIRED", "INSUFFICIENT_PERMISSION"}


def test_service_auth_failure_does_not_become_stale_or_retryable():
    error = mapped_error(
        403,
        {
            "error": {
                "code": "SERVICE_AUTHENTICATION_FAILED",
                "retryable": True,
                "details": {"reason": "CONTEXT_STALE"},
            }
        },
        "12",
    )
    assert (error.code, error.status_code) == ("AI_DEPENDENCY_UNAVAILABLE", 503)
    assert error.retryable is False
    assert core_exception_handler(error, {}).get("Retry-After") is None


def test_metadata_absent_does_not_infer_retryability_or_request_id():
    error = mapped_error(503, {"error": {"code": "CONTEXT_UNAVAILABLE"}})
    request = APIRequestFactory().get("/", HTTP_X_TRACE_ID="core-trace")
    public = core_exception_handler(error, {"request": request}).data["error"]
    assert public == {"code": "CONTEXT_UNAVAILABLE", "details": []}


def test_current_request_header_precedes_remote_and_preserves_detail_list():
    error = CoreAPIError(
        "PLAN_INVALID",
        "Kế hoạch chưa hợp lệ.",
        422,
        details=[{"field": "name", "issue": "This field is required."}],
        request_id="remote",
        reason="PLAN_INVALID",
        retryable=False,
    )
    request = APIRequestFactory().get("/", HTTP_X_REQUEST_ID="gateway")
    public = core_exception_handler(error, {"request": request}).data["error"]
    assert public["request_id"] == "gateway"
    assert public["details"] == [{"field": "name", "issue": "Trường này là bắt buộc."}]


@pytest.mark.parametrize(
    ("remote_code", "reason", "public_code"),
    [
        ("BUDGET_EXCEEDED", None, "BUDGET_EXCEEDED"),
        ("RATE_LIMITED", "BUDGET_EXCEEDED", "BUDGET_EXCEEDED"),
        ("CONTEXT_TOO_LARGE", None, "CONTEXT_TOO_LARGE"),
    ],
)
def test_size_and_budget_errors_cannot_be_marked_retryable(remote_code, reason, public_code):
    error = mapped_error(
        429,
        {"error": {"code": remote_code, "retryable": True, "details": {"reason": reason}}},
        "10",
    )
    response = core_exception_handler(error, {})
    assert (error.code, error.status_code) == (public_code, 422)
    assert response.data["error"]["retryable"] is False
    assert response.get("Retry-After") is None


@pytest.mark.parametrize("status", [401, 403])
@pytest.mark.parametrize(
    "body", [b"x" * (MAX_ERROR_RESPONSE_BYTES + 1), {"error": {"code": "UNKNOWN"}}]
)
def test_unknown_and_oversize_errors_preserve_auth_denial(status, body):
    error = mapped_error(status, body)
    assert error.status_code == status
    assert error.code in {"AUTHENTICATION_REQUIRED", "INSUFFICIENT_PERMISSION"}
