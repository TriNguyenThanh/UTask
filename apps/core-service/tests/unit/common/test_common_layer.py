"""Unit tests for the unified common/ layer (errors, handler, renderer, parser, pagination)."""

import io
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import RequestDataTooBig
from rest_framework.exceptions import ParseError, Throttled, ValidationError
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory
from rest_framework_simplejwt.exceptions import InvalidToken

from common.errors import CoreAPIError
from common.exception_handler import core_exception_handler, format_validation_issue
from common.json_validation import has_excessive_json_nesting
from common.parsers import StrictJSONParser
from common.permissions import (
    NotificationServicePermission,
    TeacherPermission,
    require_global_roles,
)
from common.renderers import EnvelopeJSONRenderer

pytestmark = pytest.mark.unit


def test_exception_handler_unifies_rate_limit_and_token_codes():
    req = APIRequestFactory().get("/api/work/projects/")

    throttled_resp = core_exception_handler(Throttled(wait=30), {"request": req})
    assert throttled_resp.status_code == 429
    assert throttled_resp.data["success"] is False
    assert throttled_resp.data["error"]["code"] == "RATE_LIMIT_EXCEEDED"

    expired_resp = core_exception_handler(InvalidToken(code="TOKEN_EXPIRED"), {"request": req})
    assert expired_resp.status_code == 401
    assert expired_resp.data["error"]["code"] == "TOKEN_EXPIRED"

    too_big_resp = core_exception_handler(RequestDataTooBig(), {"request": req})
    assert too_big_resp.status_code == 400
    assert too_big_resp.data["error"]["code"] == "VALIDATION_ERROR"


def test_exception_handler_translates_validation_and_blocks_html():
    req = APIRequestFactory().post("/api/classroom/courses/")
    resp = core_exception_handler(
        ValidationError(
            {"code": ["This field is required."], "bio": ["<script>alert(1)</script>"]}
        ),
        {"request": req},
    )
    assert resp.status_code == 400
    details = resp.data["error"]["details"]
    assert {"field": "code", "issue": "Trường này là bắt buộc."} in details
    assert any(item["field"] == "bio" and "<script>" not in item["issue"] for item in details)
    assert format_validation_issue("Unknown raw English failure") == (
        "Giá trị không hợp lệ. Vui lòng kiểm tra lại thông tin."
    )


def test_core_api_error_supports_positional_and_keyword_status():
    err1 = CoreAPIError("CONFLICT", "Xung đột dữ liệu.", 409)
    err2 = CoreAPIError("FORBIDDEN", "Không có quyền.", status_code=403)
    assert err1.status_code == 409
    assert err2.status_code == 403


def test_envelope_renderer_handles_library_detail_and_passthrough():
    renderer = EnvelopeJSONRenderer()
    rendered_detail = renderer.render({"detail": "Successfully logged out."})
    assert b'"success":true' in rendered_detail
    assert b'"data":null' in rendered_detail

    pre_wrapped = {
        "success": True,
        "message": "OK",
        "data": {"id": 1},
        "meta": None,
        "error": None,
    }
    assert b'"id":1' in renderer.render(pre_wrapped)


def test_strict_json_parser_blocks_excessive_nesting():
    nested: dict = {}
    cur = nested
    for _ in range(105):
        nxt: dict = {}
        cur["a"] = nxt
        cur = nxt
    assert has_excessive_json_nesting(nested) is True

    raw = (b'{"a":' * 105) + b"{}" + (b"}" * 105)
    parser = StrictJSONParser()
    with pytest.raises(ParseError):
        parser.parse(io.BytesIO(raw))
    _ = Request(APIRequestFactory().post("/"))


def _fake_role_user(*codes: str):
    manager = SimpleNamespace(
        filter=lambda **kwargs: SimpleNamespace(
            exists=lambda: bool(set(codes) & set(kwargs.get("role__code__in", ())))
        )
    )
    return SimpleNamespace(is_authenticated=True, global_role_assignments=manager)


def test_global_role_permissions_reject_anonymous_and_enforce_teacher_only():
    anonymous = AnonymousUser()
    with pytest.raises(CoreAPIError) as anon_exc:
        require_global_roles(anonymous, {"TEACHER"})
    assert anon_exc.value.status_code == 401
    assert anon_exc.value.code == "AUTHENTICATION_REQUIRED"

    perm = TeacherPermission()
    for denied_role in ("STUDENT", "SYSTEM_ADMIN"):
        req = APIRequestFactory().get("/")
        req.user = _fake_role_user(denied_role)
        with pytest.raises(CoreAPIError) as exc_info:
            perm.has_permission(req, view=None)
        assert exc_info.value.status_code == 403
        assert exc_info.value.code == "FORBIDDEN_TEACHER_ONLY"

    teacher_req = APIRequestFactory().get("/")
    teacher_req.user = _fake_role_user("TEACHER")
    assert perm.has_permission(teacher_req, view=None) is True


def test_notification_service_permission_handles_non_ascii_header_safely(settings):
    settings.NOTIFICATION_SERVICE_TOKEN = "valid-ascii-notification-token"
    perm = NotificationServicePermission()

    bad_req = APIRequestFactory().post("/", HTTP_X_SERVICE_TOKEN="tôken-không-hợp-lệ")
    assert perm.has_permission(bad_req, view=None) is False

    good_req = APIRequestFactory().post("/", HTTP_X_SERVICE_TOKEN="valid-ascii-notification-token")
    assert perm.has_permission(good_req, view=None) is True


def test_production_settings_requires_activation_unless_explicitly_opted_in():
    core_dir = str(Path(__file__).resolve().parents[3])
    allow_default_pw_env = "IDENTITY_ALLOW_EMAIL_DEFAULT_PASSWORD"
    base_env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.production",
        "DJANGO_SECRET_KEY": "unit-test-production-secret-key",
        "IDENTITY_REQUIRE_EMAIL_ACTIVATION": "false",
        allow_default_pw_env: "false",
    }
    blocked = subprocess.run(
        [sys.executable, "-c", "import config.settings.production"],
        cwd=core_dir,
        env=base_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert blocked.returncode != 0
    assert "IDENTITY_REQUIRE_EMAIL_ACTIVATION" in blocked.stderr

    allowed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import config.settings.production as p; assert p.DEBUG is False",
        ],
        cwd=core_dir,
        env={**base_env, allow_default_pw_env: "true"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert allowed.returncode == 0, allowed.stderr
    assert allow_default_pw_env in allowed.stderr
