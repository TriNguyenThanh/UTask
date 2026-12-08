"""PostgreSQL integration regression tests for Identity RBAC, OAuth, and session hardening."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.oauth2.client import OAuth2Error
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.interface import get_user_roles, has_global_role
from apps.accounts.models import AccountStatus, EmailChangeRequest, User, UserSession
from apps.accounts.services.oauth_accounts import OAuthAccountService
from apps.accounts.services.self_service import confirm_email_change
from apps.accounts.views.avatars import AvatarConfirmView, AvatarDeleteView, AvatarPresignView
from apps.accounts.views.profiles import BatchUsersView, PublicUserView
from apps.authentication.adapters.oauth import BoundGoogleAdapter
from apps.authentication.adapters.session_tokens import FamilyRefreshToken, token_expiry
from apps.authentication.adapters.social import IdentitySocialAccountAdapter
from apps.authentication.serializers.oauth import GoogleLoginSerializer
from apps.authentication.views.oauth import GoogleLoginView
from apps.authentication.views.passwords import PasswordSetView
from apps.authentication.views.registration import ActivationView
from apps.messaging.models import OutboxEvent
from common.errors import CoreAPIError
from infrastructure.integration import GitHubIdentityProofClient
from tests.fixtures.storage import InMemoryStorage

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

USERS_SEARCH_URL = "/api/auth/users/search"
INTERNAL_USERS_API = "/api/v1/internal/users/"
INTERNAL_ME_URL = "/users/me"
CLASSROOM_SERVICE_KEY = "classroom-internal-key-0000000000000000"
INTEGRATION_SERVICE_KEY = "integration-internal-key-00000000000000"
TEST_LOCAL_ADDR = "127.0.0.1"
SESSION_ID_KEY = "session_id"
TOKEN_FAMILY_KEY = "token_family"
REMOTE_ADDR_KEY = "REMOTE_ADDR"
TEST_PASSWORD = "NewStrongPass456!"
_GOOGLE_OAUTH_URL = "/api/auth/oauth/google"


def _issue_session_client(user: User, *, age_minutes: int = 0) -> tuple[APIClient, UserSession]:
    refresh = FamilyRefreshToken.for_user(user)
    session_id = uuid4()
    family = uuid4()
    refresh[SESSION_ID_KEY] = str(session_id)
    refresh[TOKEN_FAMILY_KEY] = str(family)
    refresh["family_exp"] = refresh["exp"]
    raw_refresh = str(refresh)
    session = UserSession.objects.create(
        id=session_id,
        user=user,
        token_family=family,
        refresh_token_hash=hashlib.sha256(raw_refresh.encode()).hexdigest(),
        refresh_jti=refresh["jti"],
        ip_address=TEST_LOCAL_ADDR,
        user_agent="pytest-identity-rbac",
        expires_at=token_expiry(refresh),
    )
    if age_minutes > 0:
        UserSession.objects.filter(pk=session.pk).update(
            created_at=timezone.now() - timedelta(minutes=age_minutes)
        )
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client, session


def _fake_google_login(email: str, uid: str = "google-uid-123"):
    account = SimpleNamespace(provider="google", uid=uid, extra_data={})
    addr = SimpleNamespace(email=email, verified=True)
    saved = {"called": False}

    def _save(_request, connect=False):
        saved["called"] = connect

    return SimpleNamespace(
        is_existing=False,
        account=account,
        email_addresses=[addr],
        user=None,
        lookup=lambda: None,
        save=_save,
        _saved=saved,
    )


def test_google_autolink_blocks_unverified_and_privileged_accounts_but_allows_verified_student(
    make_user,
    rf,
):
    unverified_student = make_user(roles=("STUDENT",), verified=False)
    teacher = make_user(roles=("TEACHER",), verified=True)
    admin = make_user(roles=(_SYSTEM_ADMIN_ROLE,), verified=True)
    verified_student = make_user(roles=("STUDENT",), verified=True)

    req = rf.post(_GOOGLE_OAUTH_URL)
    req.META[REMOTE_ADDR_KEY] = TEST_LOCAL_ADDR

    unverified_login = _fake_google_login(unverified_student.email, "g-unv")
    with pytest.raises(CoreAPIError) as unv_exc:
        OAuthAccountService.resolve_google_account(unverified_login, req)
    assert unv_exc.value.status_code == 403
    assert unv_exc.value.code == "OAUTH_EMAIL_VERIFICATION_REQUIRED"

    for priv, code_suffix in ((teacher, "g-tch"), (admin, "g-adm")):
        priv_login = _fake_google_login(priv.email, code_suffix)
        with pytest.raises(CoreAPIError) as priv_exc:
            OAuthAccountService.resolve_google_account(priv_login, req)
        assert priv_exc.value.status_code == 403
        assert priv_exc.value.code == "OAUTH_MANUAL_LINK_REQUIRED"

    ok_login = _fake_google_login(verified_student.email, "g-stu-ok")
    res = OAuthAccountService.resolve_google_account(ok_login, req)
    assert res.user.pk == verified_student.pk
    assert ok_login._saved["called"] is True


def test_suspended_user_roles_github_mapping_resend_activation_and_search_scopes(
    make_user,
    settings,
):
    settings.IDENTITY_SERVICE_KEYS = {
        "classroom": CLASSROOM_SERVICE_KEY,
        "integration": INTEGRATION_SERVICE_KEY,
    }

    suspended_teacher = make_user(roles=("TEACHER",), status=AccountStatus.SUSPENDED)
    SocialAccount.objects.create(
        user=suspended_teacher,
        provider="github",
        uid="998877",
        extra_data={},
    )
    assert get_user_roles(suspended_teacher.pk) == []
    assert has_global_role(suspended_teacher.pk, "TEACHER") is False

    gh_map = APIClient().get(
        f"{INTERNAL_USERS_API}{suspended_teacher.pk}/oauth/GITHUB",
        HTTP_X_SERVICE_KEY=INTEGRATION_SERVICE_KEY,
    )
    assert gh_map.status_code == 200
    assert gh_map.json()["data"]["mapping"] is None

    # Resend activation: TEACHER can resend to pending STUDENT, NOT to pending TEACHER/ADMIN.
    pending_student = make_user(
        roles=("STUDENT",), status=AccountStatus.PENDING_ACTIVATION, verified=False
    )
    EmailAddress.objects.create(
        user=pending_student, email=pending_student.email, primary=True, verified=False
    )
    pending_teacher = make_user(
        roles=("TEACHER",), status=AccountStatus.PENDING_ACTIVATION, verified=False
    )
    EmailAddress.objects.create(
        user=pending_teacher, email=pending_teacher.email, primary=True, verified=False
    )

    active_teacher = make_user(roles=("TEACHER",), first_name="Searchable", last_name="Teacher")
    active_admin = make_user(
        roles=(_SYSTEM_ADMIN_ROLE,), first_name="Searchable", last_name="Admin"
    )
    t_client, _ = _issue_session_client(active_teacher)
    a_client, _ = _issue_session_client(active_admin)

    denied_resend = t_client.post(
        f"{INTERNAL_USERS_API}{pending_teacher.pk}/resend-activation",
        HTTP_X_SERVICE_KEY=CLASSROOM_SERVICE_KEY,
    )
    assert denied_resend.status_code == 403
    assert denied_resend.json()["error"]["code"] == "PERMISSION_DENIED"

    ok_resend = t_client.post(
        f"{INTERNAL_USERS_API}{pending_student.pk}/resend-activation",
        HTTP_X_SERVICE_KEY=CLASSROOM_SERVICE_KEY,
    )
    assert ok_resend.status_code == 200
    assert OutboxEvent.objects.filter(aggregate_id=str(pending_student.pk)).exists()

    # Search scope: TEACHER blocked on role=SYSTEM_ADMIN and admins excluded from TEACHER results.
    admin_filter = t_client.get(f"{USERS_SEARCH_URL}?q=Searchable&role=SYSTEM_ADMIN", secure=True)
    assert admin_filter.status_code == 403
    assert admin_filter.json()["error"]["code"] == "FORBIDDEN_ADMIN_ONLY"

    generic_t = t_client.get(f"{USERS_SEARCH_URL}?q=Searchable", secure=True)
    assert generic_t.status_code == 200
    found_ids_t = {u["id"] for u in generic_t.json()["data"]["users"]}
    assert str(active_admin.pk) not in found_ids_t
    assert str(active_teacher.pk) in found_ids_t

    generic_a = a_client.get(f"{USERS_SEARCH_URL}?q=Searchable", secure=True)
    assert str(active_admin.pk) in {u["id"] for u in generic_a.json()["data"]["users"]}


def test_session_revocation_recent_login_password_set_throttles_and_internal_surface(
    make_user,
    rf,
):
    assert PublicUserView.throttle_scope == "user_lookup"
    assert BatchUsersView.throttle_scope == "user_lookup"
    assert PasswordSetView.throttle_scope == "recovery"

    # Password-set rejects stale session (> 15 min), accepts fresh session.
    oauth_user = make_user(roles=("STUDENT",), password=None)
    oauth_user.set_unusable_password()
    oauth_user.save(update_fields=["password"])
    stale_client, _ = _issue_session_client(oauth_user, age_minutes=20)
    stale_resp = stale_client.post(
        "/api/auth/password-set",
        {"new_password1": TEST_PASSWORD, "new_password2": TEST_PASSWORD},
        format="json",
        secure=True,
    )
    assert stale_resp.status_code == 403
    assert stale_resp.json()["error"]["code"] == "RECENT_LOGIN_REQUIRED"

    # Google unlink revokes other sessions while keeping current session alive.
    user = make_user(roles=("STUDENT",))
    SocialAccount.objects.create(user=user, provider="google", uid="uid-revoke-test", extra_data={})
    c_primary, s_primary = _issue_session_client(user)
    _c_other, s_other = _issue_session_client(user)

    with override_settings(IDENTITY_GOOGLE_ENABLED=True):
        fake_req = rf.delete(_GOOGLE_OAUTH_URL)
        fake_req.user = user
        fake_req.auth = {
            SESSION_ID_KEY: str(s_primary.pk),
            TOKEN_FAMILY_KEY: str(s_primary.token_family),
        }
        fake_req.META[REMOTE_ADDR_KEY] = TEST_LOCAL_ADDR
        OAuthAccountService.unlink_account(fake_req, "google", lambda _pk: None)

    s_primary.refresh_from_db()
    s_other.refresh_from_db()
    assert s_primary.is_revoked is False
    assert s_other.is_revoked is True

    # Confirming email change revokes other active sessions while preserving current session.
    _c_third, s_third = _issue_session_client(user)
    raw_token = "email-change-verify-token-01"
    EmailChangeRequest.objects.create(
        user=user,
        new_email=f"verified_{uuid4().hex[:8]}@example.edu.vn",
        token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(minutes=15),
    )
    email_req = rf.post("/api/auth/users/me/email-change/confirm")
    email_req.user = user
    email_req.auth = {
        SESSION_ID_KEY: str(s_primary.pk),
        TOKEN_FAMILY_KEY: str(s_primary.token_family),
    }
    email_req.META[REMOTE_ADDR_KEY] = TEST_LOCAL_ADDR
    confirm_email_change(email_req, raw_token)
    s_primary.refresh_from_db()
    s_third.refresh_from_db()
    assert s_primary.is_revoked is False
    assert s_third.is_revoked is True

    # Internal /users/me allows GET only (rejects PATCH/DELETE with 405).
    assert c_primary.get(INTERNAL_ME_URL).status_code == 200
    assert (
        c_primary.patch(INTERNAL_ME_URL, {"first_name": "Blocked"}, format="json").status_code
        == 405
    )
    assert c_primary.delete(INTERNAL_ME_URL, {}, format="json").status_code == 405

    # Public Auth OpenAPI excludes /api/v1/internal/ paths.
    schema = APIClient().get("/api/auth/openapi/", HTTP_ACCEPT="application/json").json()
    assert not any("/api/v1/internal/" in p for p in schema["paths"])


_AVATAR_PRESIGN_URL = "/api/auth/users/me/avatar/presigned-url"
_AVATAR_CONFIRM_URL = "/api/auth/users/me/avatar/confirm"
_USERS_PUBLIC_PREFIX = "/api/auth/users/"
_USERS_BATCH_URL = "/api/auth/users/batch"
_CACHE_CONTROL_HEADER = "Cache-Control"
_CONTENT_TYPE_KEY = "content_type"
_AVATAR_UPLOAD_SCOPE = "avatar_upload"
_LOGIN_URL = "/api/auth/login"
_REDIRECT_URI_KEY = "redirect_uri"
_OAUTH_CB_URL = "https://utask.u-code.dev/cb"
_WORK_OPENAPI_URL = "/api/work/openapi/"
_JSON_CT = "application/json"
_SYSTEM_ADMIN_ROLE = "SYSTEM_ADMIN"


def test_google_oauth_requires_id_token_google_provider_and_no_store_csrf_rotation(
    make_user,
    rf,
    monkeypatch,
):
    student = make_user(roles=("STUDENT",), verified=True)
    req = rf.post(_GOOGLE_OAUTH_URL)
    req.META[REMOTE_ADDR_KEY] = TEST_LOCAL_ADDR

    adapter = BoundGoogleAdapter(req)
    with pytest.raises(OAuth2Error):
        adapter.complete_login(req, None, None, response={})

    assert "get_social_login" not in GoogleLoginSerializer.__dict__
    assert GoogleLoginView.throttle_scope == "oauth"

    social_adapter = IdentitySocialAccountAdapter()
    github_login = _fake_google_login(student.email, "gh-unexpected")
    github_login.account.provider = "github"
    with pytest.raises(PermissionDenied):
        social_adapter.pre_social_login(req, github_login)

    unverified_login = _fake_google_login(student.email, "g-unverified")
    unverified_login.email_addresses[0].verified = False
    with pytest.raises(PermissionDenied):
        social_adapter.pre_social_login(req, unverified_login)

    valid_login = _fake_google_login(student.email, "g-valid")
    social_adapter.pre_social_login(req, valid_login)

    def _validated_google(self_serializer, _attrs):
        req_obj = self_serializer.context["request"]
        req_obj._request._identity_oauth_context = {"nonce": "n-1", "verifier": "v-1"}
        student._identity_request = req_obj
        student._identity_device = "Google OAuth"
        return {"user": student}

    monkeypatch.setattr(GoogleLoginSerializer, "validate", _validated_google)
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "oauth", "1/min")
    cache.clear()
    try:
        view = GoogleLoginView.as_view()
        factory = APIRequestFactory()
        first_req = factory.post(
            _GOOGLE_OAUTH_URL,
            {"code": "auth-code", "state": "s-1", _REDIRECT_URI_KEY: _OAUTH_CB_URL},
            format="json",
            REMOTE_ADDR=TEST_LOCAL_ADDR,
        )
        first_req.META["CSRF_COOKIE"] = "initial-csrf-token-value"
        first_resp = view(first_req)
        assert first_resp.status_code == 200
        assert first_resp[_CACHE_CONTROL_HEADER] == "no-store"
        assert first_req.META.get("CSRF_COOKIE") != "initial-csrf-token-value"

        second_req = factory.post(
            _GOOGLE_OAUTH_URL,
            {"code": "auth-code", "state": "s-1", _REDIRECT_URI_KEY: _OAUTH_CB_URL},
            format="json",
            REMOTE_ADDR=TEST_LOCAL_ADDR,
        )
        second_resp = view(second_req)
        assert second_resp.status_code == 429
    finally:
        cache.clear()


def test_avatar_presign_headers_magic_bytes_cleanup_and_throttle(
    make_user,
    monkeypatch,
):
    assert AvatarPresignView.throttle_scope == _AVATAR_UPLOAD_SCOPE
    assert AvatarConfirmView.throttle_scope == _AVATAR_UPLOAD_SCOPE
    assert AvatarDeleteView.throttle_scope == _AVATAR_UPLOAD_SCOPE

    student = make_user(roles=("STUDENT",))
    client, _ = _issue_session_client(student)
    auth_header = client._credentials["HTTP_AUTHORIZATION"]
    factory = APIRequestFactory()
    presign_view = AvatarPresignView.as_view()
    confirm_view = AvatarConfirmView.as_view()

    storage = InMemoryStorage
    storage.reset()
    with override_settings(
        IDENTITY_AVATAR_ENABLED=True,
        IDENTITY_R2_PUBLIC_URL="https://cdn.utask.test",
        CORE_STORAGE_ADAPTER="tests.fixtures.storage.InMemoryStorage",
        WORK_STORAGE_ADAPTER="tests.fixtures.storage.InMemoryStorage",
    ):
        try:
            p1 = presign_view(
                factory.post(
                    _AVATAR_PRESIGN_URL,
                    {"file_name": "a1.png", _CONTENT_TYPE_KEY: "image/png", "file_size": 128},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            p1.render()
            assert p1.status_code == 200
            d1 = json.loads(p1.content)["data"]
            assert d1["headers"]["If-None-Match"] == "*"
            assert d1["headers"]["Content-Type"] == "image/png"
            assert d1["headers"]["Content-Length"] == "128"

            key1 = d1["file_key"]
            storage.put_avatar(
                key1, content_type="image/png", content_length=128, valid_content=True
            )
            c1 = confirm_view(
                factory.post(
                    _AVATAR_CONFIRM_URL,
                    {"file_key": key1},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            assert c1.status_code == 200

            p2 = presign_view(
                factory.post(
                    _AVATAR_PRESIGN_URL,
                    {"file_name": "bad.png", _CONTENT_TYPE_KEY: "image/png", "file_size": 256},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            p2.render()
            assert p2.status_code == 200
            bad_key = json.loads(p2.content)["data"]["file_key"]
            storage.put_avatar(
                bad_key, content_type="image/png", content_length=256, valid_content=False
            )
            bad_confirm = confirm_view(
                factory.post(
                    _AVATAR_CONFIRM_URL,
                    {"file_key": bad_key},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            bad_confirm.render()
            assert bad_confirm.status_code == 400
            assert json.loads(bad_confirm.content)["error"]["code"] == "UPLOAD_METADATA_MISMATCH"
            assert storage.deleted_avatars == []
            student.profile.refresh_from_db()
            assert key1 in student.profile.avatar_url

            p3 = presign_view(
                factory.post(
                    _AVATAR_PRESIGN_URL,
                    {"file_name": "a2.png", _CONTENT_TYPE_KEY: "image/png", "file_size": 256},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            p3.render()
            key2 = json.loads(p3.content)["data"]["file_key"]
            storage.put_avatar(
                key2, content_type="image/png", content_length=256, valid_content=True
            )
            c2 = confirm_view(
                factory.post(
                    _AVATAR_CONFIRM_URL,
                    {"file_key": key2},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            assert c2.status_code == 200
            assert key1 in storage.deleted_avatars

            monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, _AVATAR_UPLOAD_SCOPE, "1/min")
            cache.clear()
            ok = presign_view(
                factory.post(
                    _AVATAR_PRESIGN_URL,
                    {"file_name": "t1.png", _CONTENT_TYPE_KEY: "image/png", "file_size": 64},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            throttled = presign_view(
                factory.post(
                    _AVATAR_PRESIGN_URL,
                    {"file_name": "t2.png", _CONTENT_TYPE_KEY: "image/png", "file_size": 64},
                    format="json",
                    HTTP_AUTHORIZATION=auth_header,
                )
            )
            assert ok.status_code == 200
            assert throttled.status_code == 429
        finally:
            cache.clear()
            storage.reset()


def test_public_user_lookup_excludes_inactive_and_system_admin_for_non_admins(make_user):
    requester = make_user(roles=("STUDENT",))
    teacher = make_user(roles=("TEACHER",))
    admin = make_user(roles=(_SYSTEM_ADMIN_ROLE,))
    active_student = make_user(roles=("STUDENT",), first_name="Học", last_name="Sinh")
    disabled_student = make_user(roles=("STUDENT",), status=AccountStatus.SUSPENDED)
    deleted_student = make_user(roles=("STUDENT",))
    deleted_student.deleted_at = timezone.now()
    deleted_student.save(update_fields=["deleted_at"])

    s_client, _ = _issue_session_client(requester)
    t_client, _ = _issue_session_client(teacher)
    a_client, _ = _issue_session_client(admin)

    for caller in (s_client, t_client):
        ok = caller.get(f"{_USERS_PUBLIC_PREFIX}{active_student.pk}", secure=True)
        assert ok.status_code == 200
        assert ok.json()["data"]["email"] == active_student.email

        assert (
            caller.get(f"{_USERS_PUBLIC_PREFIX}{disabled_student.pk}", secure=True).status_code
            == 404
        )
        assert (
            caller.get(f"{_USERS_PUBLIC_PREFIX}{deleted_student.pk}", secure=True).status_code
            == 404
        )
        assert caller.get(f"{_USERS_PUBLIC_PREFIX}{admin.pk}", secure=True).status_code == 404

        batch = caller.post(
            _USERS_BATCH_URL,
            {
                "user_ids": [
                    str(active_student.pk),
                    str(disabled_student.pk),
                    str(deleted_student.pk),
                    str(admin.pk),
                ]
            },
            format="json",
            secure=True,
        )
        assert batch.status_code == 200
        assert [row["id"] for row in batch.json()["data"]["users"]] == [str(active_student.pk)]

    assert a_client.get(f"{_USERS_PUBLIC_PREFIX}{admin.pk}", secure=True).status_code == 200
    assert (
        a_client.get(f"{_USERS_PUBLIC_PREFIX}{disabled_student.pk}", secure=True).status_code == 404
    )
    admin_batch = a_client.post(
        _USERS_BATCH_URL,
        {"user_ids": [str(active_student.pk), str(disabled_student.pk), str(admin.pk)]},
        format="json",
        secure=True,
    )
    assert admin_batch.status_code == 200
    assert {row["id"] for row in admin_batch.json()["data"]["users"]} == {
        str(active_student.pk),
        str(admin.pk),
    }


def test_login_json_only_and_throttles_protect_public_without_blocking_internal(
    make_user,
    monkeypatch,
):
    assert ActivationView.throttle_scope == "recovery"
    student = make_user(roles=("STUDENT",), password=TEST_PASSWORD)
    anon_client = APIClient()

    form_resp = anon_client.post(
        _LOGIN_URL,
        f"email={student.email}&password={TEST_PASSWORD}",
        content_type="application/x-www-form-urlencoded",
        secure=True,
    )
    assert form_resp.status_code == 415

    multipart_resp = anon_client.post(
        _LOGIN_URL,
        {"email": student.email, "password": TEST_PASSWORD},
        format="multipart",
        secure=True,
    )
    assert multipart_resp.status_code == 415

    json_resp = anon_client.post(
        _LOGIN_URL,
        {"email": student.email, "password": TEST_PASSWORD},
        format="json",
        secure=True,
    )
    assert json_resp.status_code == 200

    # Global anon throttle applies to public endpoints while S2S internal routes stay exempt.
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "anon", "1/min")
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "recovery", "1/min")
    cache.clear()
    try:
        assert anon_client.get("/api/auth/.well-known/jwks.json", secure=True).status_code == 200
        assert anon_client.get("/api/auth/.well-known/jwks.json", secure=True).status_code == 429

        for _ in range(3):
            assert anon_client.get("/.well-known/jwks.json").status_code == 200
            status_resp = anon_client.post(
                "/api/v1/internal/auth/session-status",
                HTTP_X_SERVICE_KEY="test-ai-identity-service-key-000000000000",
                HTTP_AUTHORIZATION="Bearer invalid-token",
            )
            assert status_resp.status_code == 200

        s_client, _ = _issue_session_client(student)
        first_del = s_client.delete(
            "/api/auth/users/me",
            {"current_password": "WrongPassword123!"},
            format="json",
            secure=True,
        )
        assert first_del.status_code == 400
        second_del = s_client.delete(
            "/api/auth/users/me",
            {"current_password": "WrongPassword123!"},
            format="json",
            secure=True,
        )
        assert second_del.status_code == 429
    finally:
        cache.clear()


def test_github_identity_proof_client_enforces_url_redirect_and_size_bounds(monkeypatch):
    record = {
        "verifier": "v",
        _REDIRECT_URI_KEY: _OAUTH_CB_URL,
        "expires_at": "2026-01-01T00:00:00Z",
    }
    user_id = uuid4()

    for bad_url in (
        "ftp://integration:8000",
        "https://integration:8000/nested",
        "https://user@host",
    ):
        with override_settings(IDENTITY_INTEGRATION_URL=bad_url, IDENTITY_INTEGRATION_KEY="k" * 32):
            with pytest.raises(CoreAPIError) as bad_exc:
                GitHubIdentityProofClient.exchange_identity(user_id, "code", record)
            assert bad_exc.value.status_code == 503
            assert bad_exc.value.code == "OAUTH_PROVIDER_UNAVAILABLE"

    redirect_resp = MagicMock(status_code=302)
    redirect_resp.__enter__.return_value = redirect_resp
    with (
        override_settings(
            IDENTITY_INTEGRATION_URL="http://integration-service:8000",
            IDENTITY_INTEGRATION_KEY="k" * 32,
        ),
        patch("infrastructure.integration.requests.post", return_value=redirect_resp) as post_mock,
        pytest.raises(CoreAPIError) as redir_exc,
    ):
        GitHubIdentityProofClient.exchange_identity(user_id, "code", record)
    assert redir_exc.value.status_code == 503
    assert post_mock.call_args.kwargs["allow_redirects"] is False
    assert post_mock.call_args.kwargs["stream"] is True
    assert redirect_resp.__exit__.called

    oversize_resp = MagicMock(status_code=200)
    oversize_resp.iter_content.return_value = [b"x" * 600_000, b"y" * 600_000]
    oversize_resp.__enter__.return_value = oversize_resp
    with (
        override_settings(
            IDENTITY_INTEGRATION_URL="http://integration-service:8000",
            IDENTITY_INTEGRATION_KEY="k" * 32,
        ),
        patch("infrastructure.integration.requests.post", return_value=oversize_resp),
        pytest.raises(CoreAPIError) as big_exc,
    ):
        GitHubIdentityProofClient.exchange_identity(user_id, "code", record)
    assert big_exc.value.status_code == 503
    assert oversize_resp.__exit__.called


def test_public_openapi_excludes_internal_work_key_caches_and_throttles(monkeypatch):
    anon = APIClient()
    cache.clear()
    try:
        openapi_urls = (
            "/openapi/",
            "/api/auth/openapi/",
            "/api/classroom/openapi/",
            _WORK_OPENAPI_URL,
        )
        for url in openapi_urls:
            resp = anon.get(url, HTTP_ACCEPT=_JSON_CT)
            assert resp.status_code == 200
            assert resp[_CACHE_CONTROL_HEADER] == "public, max-age=60"
            doc = resp.json()
            assert not any("/api/v1/internal/" in p for p in doc["paths"])
            assert "WorkServiceKey" not in doc.get("components", {}).get("securitySchemes", {})

        with patch(
            "drf_spectacular.generators.SchemaGenerator.get_schema",
            return_value={"openapi": "3.1.0", "paths": {}},
        ) as gen_mock:
            cache.clear()
            first = anon.get(
                f"{_WORK_OPENAPI_URL}?lang=arbitrary-buster&version=inject",
                HTTP_ACCEPT=_JSON_CT,
            )
            second = anon.get(
                f"{_WORK_OPENAPI_URL}?lang=other-buster&version=99",
                HTTP_ACCEPT=_JSON_CT,
            )
            assert first.status_code == 200
            assert second.status_code == 200
            assert gen_mock.call_count == 1

        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "openapi_docs", "1/min")
        cache.clear()
        assert anon.get(_WORK_OPENAPI_URL, HTTP_ACCEPT=_JSON_CT).status_code == 200
        assert anon.get(_WORK_OPENAPI_URL, HTTP_ACCEPT=_JSON_CT).status_code == 429
    finally:
        cache.clear()
