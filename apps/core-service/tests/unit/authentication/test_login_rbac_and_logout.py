"""Unit tests for US2-01 login validation, RBAC permissions, and session logout/revocation."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIRequestFactory
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from apps.accounts.models import AccountStatus
from apps.accounts.permissions import (
    SystemAdminPermission,
    TeacherOrAdminPermission,
    require_global_roles,
)
from apps.authentication.serializers.auth import LoginRequestSerializer
from apps.authentication.services.password_authentication import PasswordAuthenticationService
from apps.authentication.services.session_service import SessionService, require_current_session
from common.errors import CoreAPIError

pytestmark = pytest.mark.unit


@pytest.mark.case_id("TC_US2_01_001", "TC_US2_01_003", "TC_US2_01_007")
def test_login_request_serializer_validates_credentials_bounds_and_normalization():
    factory = APIRequestFactory()
    raw_request = factory.post("/api/auth/login")
    wrapped_request = SimpleNamespace(_request=raw_request)

    # Rejects empty payload, missing password, dual email+username, extra fields, and >100 dev name
    for bad_payload in [
        {},
        {"email": "sv@utask.edu.vn"},
        {"username": "sv01", "password": ""},
        {"email": "sv@utask.edu.vn", "username": "sv01", "password": "StrongPass123!"},
        {"email": "sv@utask.edu.vn", "password": "StrongPass123!", "extra": "unexpected"},
        {"email": "sv@utask.edu.vn", "password": "StrongPass123!", "device_name": "D" * 101},
    ]:
        ser = LoginRequestSerializer(data=bad_payload, context={"request": wrapped_request})
        assert not ser.is_valid(), f"Expected invalid for {bad_payload}"

    # Invalid credentials raise AuthenticationFailed(INVALID_CREDENTIALS) (TC_US2_01_002)
    with patch("apps.authentication.serializers.auth.authenticate", return_value=None):
        ser = LoginRequestSerializer(
            data={"email": "  SV01@UTask.edu.vn ", "password": "WrongPassword!"},
            context={"request": wrapped_request},
        )
        with pytest.raises(AuthenticationFailed) as auth_exc:
            ser.is_valid(raise_exception=True)
        assert auth_exc.value.detail["code"] == "INVALID_CREDENTIALS"

    # Valid email or username is stripped/lowercased and device_name=100 boundary succeeds
    active_user = SimpleNamespace(
        pk=uuid4(),
        email="sv01@utask.edu.vn",
        account_status=AccountStatus.ACTIVE,
        is_active=True,
        emailaddress_set=MagicMock(),
    )
    active_user.emailaddress_set.filter.return_value.first.return_value = SimpleNamespace(
        verified=True
    )
    with (
        patch(
            "apps.authentication.serializers.auth.authenticate", return_value=active_user
        ) as mock_auth,
        patch(
            "apps.authentication.serializers.auth.settings.ACCOUNT_EMAIL_VERIFICATION",
            "mandatory",
        ),
    ):
        ser = LoginRequestSerializer(
            data={
                "username": "  SV_01 ",
                "password": "StrongPass123!",
                "device_name": "D" * 100,
            },
            context={"request": wrapped_request},
        )
        assert ser.is_valid(), ser.errors
        assert ser.validated_data["username"] == "sv_01"
        assert ser.validated_data["device_name"] == "D" * 100
        assert active_user._identity_request is wrapped_request
        assert active_user._identity_device == "D" * 100
        mock_auth.assert_called_once()


@pytest.mark.case_id("TC_US2_01_002", "TC_US2_01_008")
def test_password_auth_and_email_verification_cover_account_status_branches():
    # ACTIVE account passes
    active_user = SimpleNamespace(account_status=AccountStatus.ACTIVE, is_active=True)
    PasswordAuthenticationService.validate_login_account(active_user)

    # SUSPENDED account -> 403 ACCOUNT_SUSPENDED
    suspended_user = SimpleNamespace(account_status=AccountStatus.SUSPENDED, is_active=False)
    with pytest.raises(CoreAPIError) as susp_exc:
        PasswordAuthenticationService.validate_login_account(suspended_user)
    assert susp_exc.value.status_code == 403
    assert susp_exc.value.code == "ACCOUNT_SUSPENDED"

    # Pending/inactive -> 403 ACCOUNT_PENDING_ACTIVATION
    inactive_user = SimpleNamespace(
        account_status=AccountStatus.PENDING_ACTIVATION, is_active=False
    )
    with pytest.raises(CoreAPIError) as pend_exc:
        PasswordAuthenticationService.validate_login_account(inactive_user)
    assert pend_exc.value.status_code == 403
    assert pend_exc.value.code == "ACCOUNT_PENDING_ACTIVATION"

    # Unverified email under mandatory setting -> 403 ACCOUNT_PENDING_ACTIVATION
    unverified_user = SimpleNamespace(email="sv@utask.edu.vn", emailaddress_set=MagicMock())
    unverified_user.emailaddress_set.filter.return_value.first.return_value = SimpleNamespace(
        verified=False
    )
    with (
        patch(
            "apps.authentication.serializers.auth.settings.ACCOUNT_EMAIL_VERIFICATION",
            "mandatory",
        ),
        pytest.raises(CoreAPIError) as ver_exc,
    ):
        LoginRequestSerializer.validate_email_verification_status(unverified_user)
    assert ver_exc.value.status_code == 403
    assert ver_exc.value.code == "ACCOUNT_PENDING_ACTIVATION"


@pytest.mark.case_id("TC_US2_01_005", "TC_US2_01_009")
def test_global_role_permissions_enforce_admin_and_teacher_matrices():
    def _user(has_role: bool, *, is_authenticated: bool = True):
        user = SimpleNamespace(
            is_authenticated=is_authenticated,
            global_role_assignments=MagicMock(),
        )
        user.global_role_assignments.filter.return_value.exists.return_value = has_role
        return user

    # Unauthenticated user -> 401 AUTHENTICATION_REQUIRED
    unauth_user = _user(False, is_authenticated=False)
    with pytest.raises(CoreAPIError) as unauth_exc:
        require_global_roles(unauth_user, {"SYSTEM_ADMIN"})
    assert unauth_exc.value.status_code == 401
    assert unauth_exc.value.code == "AUTHENTICATION_REQUIRED"

    # Admin-only rejects non-admin with FORBIDDEN_ADMIN_ONLY
    non_admin = _user(False)
    with pytest.raises(CoreAPIError) as admin_exc:
        require_global_roles(non_admin, {"SYSTEM_ADMIN"})
    assert admin_exc.value.status_code == 403
    assert admin_exc.value.code == "FORBIDDEN_ADMIN_ONLY"
    assert SystemAdminPermission().has_permission(SimpleNamespace(user=_user(True)), None) is True

    # Teacher-or-admin rejects STUDENT with FORBIDDEN_TEACHER_OR_ADMIN
    student = _user(False)
    with pytest.raises(CoreAPIError) as teacher_exc:
        require_global_roles(student, {"SYSTEM_ADMIN", "TEACHER"})
    assert teacher_exc.value.status_code == 403
    assert teacher_exc.value.code == "FORBIDDEN_TEACHER_OR_ADMIN"
    assert (
        TeacherOrAdminPermission().has_permission(SimpleNamespace(user=_user(True)), None) is True
    )


@pytest.mark.case_id("TC_US2_01_006", "TC_US2_01_010")
def test_require_current_session_and_logout_current_cover_all_branches():
    user = SimpleNamespace(pk=uuid4(), is_active=True)
    token = {"session_id": str(uuid4()), "token_family": str(uuid4())}

    # Inactive user -> 401 TOKEN_REVOKED
    with pytest.raises(AuthenticationFailed) as inactive_exc:
        require_current_session(SimpleNamespace(pk=user.pk, is_active=False), token)
    assert inactive_exc.value.detail["code"] == "TOKEN_REVOKED"

    # Revoked or missing session -> 401 TOKEN_REVOKED
    with (
        patch("apps.authentication.services.session_service.UserSession.objects") as mock_sessions,
        pytest.raises(AuthenticationFailed) as revoked_exc,
    ):
        mock_sessions.filter.return_value.exists.return_value = False
        require_current_session(user, token)
    assert revoked_exc.value.detail["code"] == "TOKEN_REVOKED"

    # Active session succeeds
    with patch("apps.authentication.services.session_service.UserSession.objects") as mock_sessions:
        mock_sessions.filter.return_value.exists.return_value = True
        require_current_session(user, token)

    # logout_current branches
    req = SimpleNamespace(
        user=user,
        auth={"session_id": token["session_id"], "token_family": token["token_family"]},
        META={"REMOTE_ADDR": "127.0.0.1", "HTTP_USER_AGENT": "pytest"},
    )
    locked_user_qs = MagicMock()
    locked_user_qs.get.return_value = user

    # Branch 1: Malformed refresh token -> InvalidToken
    with (
        patch(
            "apps.authentication.services.session_service.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch(
            "apps.authentication.services.session_service.User.objects.select_for_update",
            return_value=locked_user_qs,
        ),
        patch("apps.authentication.services.session_service.require_current_session"),
        patch(
            "apps.authentication.services.session_service.UntypedToken",
            side_effect=TokenError("bad"),
        ),
        pytest.raises(InvalidToken),
    ):
        SessionService.logout_current(req, "bad-token", lambda _raw: ("resp", True))

    # Branch 2: Refresh token belongs to a different family/device -> ValidationError
    wrong_token = {"token_type": "refresh", "sub": str(user.pk), "token_family": str(uuid4())}
    with (
        patch(
            "apps.authentication.services.session_service.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch(
            "apps.authentication.services.session_service.User.objects.select_for_update",
            return_value=locked_user_qs,
        ),
        patch("apps.authentication.services.session_service.require_current_session"),
        patch(
            "apps.authentication.services.session_service.UntypedToken", return_value=wrong_token
        ),
        pytest.raises(serializers.ValidationError),
    ):
        SessionService.logout_current(req, "other-device-refresh", lambda _raw: ("resp", True))

    # Branch 3: Matching refresh token + succeeded logout revokes session family & records audit
    good_token = {
        "token_type": "refresh",
        "sub": str(user.pk),
        "token_family": token["token_family"],
    }
    session_obj = SimpleNamespace(refresh_jti="jti-1")
    outstanding_obj = SimpleNamespace(token="raw-refresh-token")
    with (
        patch(
            "apps.authentication.services.session_service.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch(
            "apps.authentication.services.session_service.User.objects.select_for_update",
            return_value=locked_user_qs,
        ),
        patch("apps.authentication.services.session_service.require_current_session"),
        patch("apps.authentication.services.session_service.UntypedToken", return_value=good_token),
        patch(
            "apps.authentication.services.session_service.UserSession.objects.get",
            return_value=session_obj,
        ),
        patch(
            "apps.authentication.services.session_service.OutstandingToken.objects.get",
            return_value=outstanding_obj,
        ),
        patch("apps.authentication.services.session_service.revoke_sessions") as mock_revoke,
        patch("apps.authentication.services.session_service.audit") as mock_audit,
    ):
        resp = SessionService.logout_current(
            req, "valid-refresh", lambda raw: (f"logged-out:{raw}", True)
        )
    assert resp == "logged-out:raw-refresh-token"
    mock_revoke.assert_called_once_with(user, "LOGOUT", family=token["token_family"])
    mock_audit.assert_called_once_with(user, "LOGOUT", req)

    # Branch 4: Unsuccessful library logout skips revoke_sessions & audit
    with (
        patch(
            "apps.authentication.services.session_service.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch(
            "apps.authentication.services.session_service.User.objects.select_for_update",
            return_value=locked_user_qs,
        ),
        patch("apps.authentication.services.session_service.require_current_session"),
        patch(
            "apps.authentication.services.session_service.UserSession.objects.get",
            return_value=session_obj,
        ),
        patch(
            "apps.authentication.services.session_service.OutstandingToken.objects.get",
            return_value=outstanding_obj,
        ),
        patch("apps.authentication.services.session_service.revoke_sessions") as mock_revoke_no,
        patch("apps.authentication.services.session_service.audit") as mock_audit_no,
    ):
        resp_fail = SessionService.logout_current(req, None, lambda _raw: ("failed", False))
    assert resp_fail == "failed"
    mock_revoke_no.assert_not_called()
    mock_audit_no.assert_not_called()


@pytest.mark.case_id("TC_US2_01_006", "TC_US2_01_011")
def test_rotate_refresh_detects_replay_and_revokes_family():
    user_id, session_id, family_id = uuid4(), uuid4(), uuid4()
    verified_claims = {
        "token_type": "refresh",
        "sub": str(user_id),
        "session_id": str(session_id),
        "token_family": str(family_id),
    }
    user = SimpleNamespace(pk=user_id, is_active=True)
    session = SimpleNamespace(
        pk=session_id,
        is_revoked=False,
        refresh_token_hash="different-hash-already-rotated",
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    req = SimpleNamespace(META={"REMOTE_ADDR": "127.0.0.1", "HTTP_USER_AGENT": "pytest"})

    with (
        patch(
            "apps.authentication.services.session_service.UntypedToken",
            return_value=verified_claims,
        ),
        patch(
            "apps.authentication.services.session_service.transaction.atomic",
            side_effect=lambda: nullcontext(),
        ),
        patch("apps.authentication.services.session_service.User.objects") as mock_user_mgr,
        patch("apps.authentication.services.session_service.UserSession.objects") as mock_sess_mgr,
        patch("apps.authentication.services.session_service.revoke_sessions") as mock_revoke,
        patch("apps.authentication.services.session_service.audit") as mock_audit,
        pytest.raises(CoreAPIError) as replay_exc,
    ):
        mock_user_mgr.select_for_update.return_value.filter.return_value.first.return_value = user
        mock_sess_mgr.filter.return_value.first.return_value = session
        SessionService.rotate_refresh("stale-refresh-token", req, lambda: {})

    assert replay_exc.value.status_code == 401
    assert replay_exc.value.code == "TOKEN_REPLAY_ATTACK_DETECTED"
    mock_revoke.assert_called_once_with(user, "REPLAY_ATTACK", family=family_id)
    mock_audit.assert_called_once_with(
        user, "SECURITY_TOKEN_REPLAY_DETECTED", req, session_id=str(session_id)
    )
