"""Integration security tests for auth, JWT, session revocation, throttling, and audit logs."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.db import DatabaseError, connection, transaction
from django.test import override_settings
from django.utils import timezone
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import AccountStatus, AuditLog, GlobalRoleCode, UserSession

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

PASSWORD = "StrongPassword123!"


def _login(email: str, *, password: str = PASSWORD, remote_addr: str = "127.0.0.1"):
    client = APIClient()
    response = client.post(
        "/api/auth/login",
        {"email": email, "password": password, "device_name": "Security Browser"},
        format="json",
        secure=True,
        REMOTE_ADDR=remote_addr,
    )
    return client, response


@pytest.mark.case_id("TC_SEC01_001", "TC_SEC01_002", "TC_SEC01_003")
def test_jwt_rs256_valid_tampered_and_expired_tokens(make_user, settings):
    user = make_user(password=PASSWORD)
    client, login_resp = _login(user.email)
    assert login_resp.status_code == 200
    valid_token = login_resp.json()["data"]["access"]
    session = UserSession.objects.get(user=user)

    client.credentials(HTTP_AUTHORIZATION=f"Bearer {valid_token}")
    ok = client.get("/api/auth/users/me", secure=True)
    assert ok.status_code == 200
    assert ok.json()["data"]["id"] == str(user.pk)

    # TC_SEC01_002: tampered signature signed by a different RSA key -> 401 INVALID_TOKEN
    rogue_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    rogue_pem = rogue_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    now = timezone.now()
    rogue_token = jwt.encode(
        {
            "sub": str(user.pk),
            "session_id": str(session.pk),
            "token_family": str(session.token_family),
            "token_type": "access",
            "iss": settings.IDENTITY_JWT_ISSUER,
            "aud": settings.IDENTITY_JWT_AUDIENCE,
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=5)).timestamp()),
        },
        rogue_pem,
        algorithm="RS256",
    )
    rogue_client = APIClient()
    rogue_client.credentials(HTTP_AUTHORIZATION=f"Bearer {rogue_token}")
    bad_sig = rogue_client.get("/api/auth/users/me", secure=True)
    assert bad_sig.status_code == 401
    assert bad_sig.json()["error"]["code"] == "INVALID_TOKEN"

    # TC_SEC01_003: expired RS256 token signed by real key -> 401 TOKEN_EXPIRED
    expired_token = jwt.encode(
        {
            "sub": str(user.pk),
            "session_id": str(session.pk),
            "token_family": str(session.token_family),
            "token_type": "access",
            "iss": settings.IDENTITY_JWT_ISSUER,
            "aud": settings.IDENTITY_JWT_AUDIENCE,
            "iat": int((now - timedelta(minutes=10)).timestamp()),
            "exp": int((now - timedelta(seconds=1)).timestamp()),
        },
        settings.SIMPLE_JWT["SIGNING_KEY"],
        algorithm="RS256",
    )
    expired_client = APIClient()
    expired_client.credentials(HTTP_AUTHORIZATION=f"Bearer {expired_token}")
    expired_resp = expired_client.get("/api/auth/users/me", secure=True)
    assert expired_resp.status_code == 401
    assert expired_resp.json()["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.case_id("TC_SEC01_006", "TC_SEC01_007", "TC_SEC01_008", "TC_SEC01_015")
def test_cookie_flags_csrf_no_store_refresh_rotation_and_replay_revokes_family(make_user):
    user = make_user(password=PASSWORD)

    # TC_SEC01_015: /api/auth/csrf sets csrftoken cookie and Cache-Control: no-store
    csrf_resp = APIClient().get("/api/auth/csrf", secure=True)
    assert csrf_resp.status_code == 200
    assert "csrftoken" in csrf_resp.cookies
    assert "no-store" in csrf_resp.headers.get("Cache-Control", "")

    # TC_SEC01_006: refresh_token cookie has HttpOnly, Secure, SameSite=Lax, Path=/api/auth
    api_client, login_resp = _login(user.email)
    assert login_resp.status_code == 200
    refresh_cookie = login_resp.cookies["refresh_token"]
    csrf_cookie = login_resp.cookies["csrftoken"]
    assert refresh_cookie["httponly"] is True
    assert refresh_cookie["secure"] is True
    assert refresh_cookie["samesite"] == "Lax"
    assert refresh_cookie["path"] == "/api/auth"
    original_refresh = refresh_cookie.value

    # TC_SEC01_007: valid refresh with CSRF header rotates token
    refresh_client = APIClient(enforce_csrf_checks=True)
    refresh_client.cookies["refresh_token"] = original_refresh
    refresh_client.cookies["csrftoken"] = csrf_cookie.value
    rotated = refresh_client.post(
        "/api/auth/refresh",
        {},
        format="json",
        HTTP_ORIGIN="https://localhost",
        HTTP_X_CSRFTOKEN=csrf_cookie.value,
        secure=True,
    )
    assert rotated.status_code == 200
    rotated_access = rotated.json()["data"]["access"]
    assert rotated.cookies["refresh_token"].value != original_refresh
    assert rotated.cookies["refresh_token"]["httponly"] is True
    assert rotated.cookies["refresh_token"]["path"] == "/api/auth"

    # TC_SEC01_008: replaying superseded refresh token revokes whole token family & records AuditLog
    replay_client = APIClient(enforce_csrf_checks=True)
    replay_client.cookies["refresh_token"] = original_refresh
    replay_client.cookies["csrftoken"] = csrf_cookie.value
    replay = replay_client.post(
        "/api/auth/refresh",
        {},
        format="json",
        HTTP_ORIGIN="https://localhost",
        HTTP_X_CSRFTOKEN=csrf_cookie.value,
        secure=True,
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "TOKEN_REPLAY_ATTACK_DETECTED"

    session = UserSession.objects.get(user=user)
    assert session.is_revoked is True
    assert session.revoked_reason == "REPLAY_ATTACK"
    assert AuditLog.objects.filter(
        target_user_id=str(user.pk),
        action="SECURITY_TOKEN_REPLAY_DETECTED",
    ).exists()

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {rotated_access}")
    after_replay = api_client.get("/api/auth/users/me", secure=True)
    assert after_replay.status_code == 401
    assert after_replay.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.case_id("TC_SEC01_009", "TC_SEC01_010")
def test_axes_brute_force_lockout_and_admin_unlock(make_user, settings):
    user = make_user(password=PASSWORD)
    admin = make_user(roles=(GlobalRoleCode.SYSTEM_ADMIN,), password=PASSWORD)
    _, admin_login = _login(admin.email, remote_addr="10.0.0.2")
    admin_client = APIClient()
    admin_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_login.json()['data']['access']}")

    anon = APIClient()
    limit = settings.AXES_FAILURE_LIMIT
    for _ in range(limit - 1):
        fail = anon.post(
            "/api/auth/login",
            {"email": user.email, "password": "WrongPassword!999"},
            format="json",
            secure=True,
            REMOTE_ADDR="10.0.0.44",
        )
        assert fail.status_code == 401

    locked = anon.post(
        "/api/auth/login",
        {"email": user.email, "password": "WrongPassword!999"},
        format="json",
        secure=True,
        REMOTE_ADDR="10.0.0.44",
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"

    # Even valid password stays locked until admin unlock.
    still_locked = anon.post(
        "/api/auth/login",
        {"email": user.email, "password": PASSWORD},
        format="json",
        secure=True,
        REMOTE_ADDR="10.0.0.44",
    )
    assert still_locked.status_code == 429

    # TC_SEC01_010: Admin unlocks account -> user logs in again
    unlock = admin_client.post(
        f"/api/auth/admin/users/{user.pk}/unlock-login",
        {},
        format="json",
        secure=True,
    )
    assert unlock.status_code == 200
    assert unlock.json()["data"]["is_login_locked"] is False

    _, recovered = _login(user.email, remote_addr="10.0.0.44")
    assert recovered.status_code == 200


@pytest.mark.case_id("TC_SEC01_011", "TC_SEC01_012", "TC_SEC01_013")
def test_password_change_device_revoke_logout_all_and_admin_revoke_invalidate_tokens(make_user):
    user = make_user(password=PASSWORD)
    admin = make_user(roles=(GlobalRoleCode.SYSTEM_ADMIN,), password=PASSWORD)
    _, admin_login = _login(admin.email, remote_addr="10.0.0.2")
    admin_client = APIClient()
    admin_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_login.json()['data']['access']}")

    _, login_1 = _login(user.email, remote_addr="10.0.1.1")
    _, login_2 = _login(user.email, remote_addr="10.0.1.2")
    c1 = APIClient()
    c1.credentials(HTTP_AUTHORIZATION=f"Bearer {login_1.json()['data']['access']}")
    c2 = APIClient()
    c2.credentials(HTTP_AUTHORIZATION=f"Bearer {login_2.json()['data']['access']}")

    # TC_SEC01_011: password change revokes other active sessions
    new_pw = "NewStrongPassword456!"
    pw_change = c1.post(
        "/api/auth/password-change",
        {"old_password": PASSWORD, "new_password1": new_pw, "new_password2": new_pw},
        format="json",
        secure=True,
    )
    assert pw_change.status_code == 200
    revoked_after_pw = c2.get("/api/auth/users/me", secure=True)
    assert revoked_after_pw.status_code == 401
    assert revoked_after_pw.json()["error"]["code"] == "TOKEN_REVOKED"

    # TC_SEC01_012: single device revoke & logout-all
    _, login_a = _login(user.email, password=new_pw, remote_addr="10.0.1.3")
    _, login_b = _login(user.email, password=new_pw, remote_addr="10.0.1.4")
    ca = APIClient()
    ca.credentials(HTTP_AUTHORIZATION=f"Bearer {login_a.json()['data']['access']}")
    cb = APIClient()
    cb.credentials(HTTP_AUTHORIZATION=f"Bearer {login_b.json()['data']['access']}")

    refresh_b_hash = hashlib.sha256(login_b.cookies["refresh_token"].value.encode()).hexdigest()
    session_b = UserSession.objects.get(refresh_token_hash=refresh_b_hash)
    revoke_b = ca.delete(f"/api/auth/sessions/{session_b.pk}", secure=True)
    assert revoke_b.status_code == 200
    assert cb.get("/api/auth/users/me", secure=True).status_code == 401

    logout_all = ca.post("/api/auth/logout-all", {}, format="json", secure=True)
    assert logout_all.status_code == 200
    assert ca.get("/api/auth/users/me", secure=True).status_code == 401

    # TC_SEC01_013: admin revoke-all and suspend invalidate live sessions
    _, login_c = _login(user.email, password=new_pw, remote_addr="10.0.1.5")
    cc = APIClient()
    cc.credentials(HTTP_AUTHORIZATION=f"Bearer {login_c.json()['data']['access']}")
    assert (
        admin_client.post(
            f"/api/auth/admin/users/{user.pk}/sessions/revoke-all", {}, format="json", secure=True
        ).status_code
        == 200
    )
    assert cc.get("/api/auth/users/me", secure=True).status_code == 401

    _, login_d = _login(user.email, password=new_pw, remote_addr="10.0.1.6")
    cd = APIClient()
    cd.credentials(HTTP_AUTHORIZATION=f"Bearer {login_d.json()['data']['access']}")
    suspend = admin_client.patch(
        f"/api/auth/admin/users/{user.pk}/status",
        {"status": AccountStatus.SUSPENDED, "reason": "Vi phạm bảo mật"},
        format="json",
        secure=True,
    )
    assert suspend.status_code == 200
    assert cd.get("/api/auth/users/me", secure=True).status_code == 401


@pytest.mark.case_id("TC_SEC05_004", "TC_SEC05_005")
def test_scoped_rate_throttle_returns_429_rate_limit_exceeded(make_user, settings):
    teacher = make_user(
        roles=(GlobalRoleCode.TEACHER,),
        password=PASSWORD,
        first_name="SvSearch",
        last_name="One",
    )
    make_user(
        roles=(GlobalRoleCode.STUDENT,),
        password=PASSWORD,
        first_name="SvTarget",
        last_name="Two",
    )
    _, login_resp = _login(teacher.email)
    assert login_resp.status_code == 200
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login_resp.json()['data']['access']}")

    tight_rates = {
        **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
        "user_search": "2/min",
        "recovery": "2/min",
    }
    tight_rf = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_RATES": tight_rates}

    with override_settings(REST_FRAMEWORK=tight_rf):
        api_settings.reload()
        old_class_rates = ScopedRateThrottle.THROTTLE_RATES
        ScopedRateThrottle.THROTTLE_RATES = tight_rates
        try:
            # TC_SEC05_004: user_search allows 2 requests, 3rd returns 429 RATE_LIMIT_EXCEEDED
            assert client.get("/api/auth/users/search?q=Sv", secure=True).status_code == 200
            assert client.get("/api/auth/users/search?q=Sv", secure=True).status_code == 200
            throttled_search = client.get("/api/auth/users/search?q=Sv", secure=True)
            assert throttled_search.status_code == 429
            assert throttled_search.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"

            # TC_SEC05_005: recovery scope throttles repeated password reset requests
            anon = APIClient()
            payload = {"email": "nobody-throttle@example.edu.vn"}
            assert (
                anon.post(
                    "/api/auth/password-reset/request", payload, format="json", secure=True
                ).status_code
                < 500
            )
            assert (
                anon.post(
                    "/api/auth/password-reset/request", payload, format="json", secure=True
                ).status_code
                < 500
            )
            throttled_recovery = anon.post(
                "/api/auth/password-reset/request", payload, format="json", secure=True
            )
            assert throttled_recovery.status_code == 429
            assert throttled_recovery.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        finally:
            ScopedRateThrottle.THROTTLE_RATES = old_class_rates
            api_settings.reload()


@pytest.mark.case_id("TC_SEC05_012")
def test_postgres_audit_logs_immutable_trigger_blocks_update_and_delete():
    entry = AuditLog.objects.create(
        actor_id=str(uuid4()),
        action="SECURITY_CHECK",
        target_user_id=str(uuid4()),
        ip_address="127.0.0.1",
        user_agent="pytest-security",
        details={"case": "TC_SEC05_012"},
    )
    entry_id = str(entry.pk)
    with pytest.raises(DatabaseError, match="Audit logs are immutable"):
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE audit_logs SET action = %s WHERE id = %s",
                    ["TAMPERED", entry_id],
                )
    with pytest.raises(DatabaseError, match="Audit logs are immutable"):
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM audit_logs WHERE id = %s", [entry_id])

    assert AuditLog.objects.filter(pk=entry.pk, action="SECURITY_CHECK").exists()
