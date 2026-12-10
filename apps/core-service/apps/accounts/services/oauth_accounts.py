"""Google account resolution and GitHub link/unlink transactions owned by Identity."""

import secrets

from allauth.account.models import EmailAddress
from allauth.socialaccount.adapter import get_adapter
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.oauth2.utils import generate_code_challenge
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.utils.http import urlencode

from apps.accounts.models import (
    AccountStatus,
    GlobalRole,
    GlobalRoleCode,
    SessionRevocationReason,
    User,
    UserGlobalRole,
    UserProfile,
)
from apps.authentication.adapters.oauth import BoundGoogleAdapter
from apps.authentication.oauth.context import consume_context, create_context
from apps.authentication.services.session_service import (
    audit,
    require_current_session,
    revoke_sessions,
)
from apps.messaging.services.outbox import emit_identity_event, emit_identity_user
from common.errors import CoreAPIError
from infrastructure.integration import GitHubIdentityProofClient

IDENTITY_USER_UPDATED_EVENT = "identity.user.updated"


class OAuthAccountService:
    """Provider identity is verified by allauth/Integration before local business changes."""

    @staticmethod
    def require_active_google_account(user):
        if user.is_active:
            return
        codes = {
            AccountStatus.SUSPENDED: ("ACCOUNT_SUSPENDED", 403),
            AccountStatus.PENDING_ACTIVATION: ("ACCOUNT_PENDING_ACTIVATION", 403),
        }
        code, status = (
            ("ACCOUNT_UNAVAILABLE", 403)
            if user.deleted_at
            else codes.get(user.account_status, ("ACCOUNT_UNAVAILABLE", 403))
        )
        raise CoreAPIError(code, "Tài khoản không đủ điều kiện đăng nhập.", status_code=status)

    @staticmethod
    def resolve_google_account(login, request, *, lookup: bool = True):
        if lookup:
            login.lookup()
        if not login.is_existing:
            verified = [
                address.email.lower() for address in login.email_addresses if address.verified
            ]
            existing = User.objects.filter(email__in=verified).first()
            if existing:
                with transaction.atomic():
                    current = User.objects.select_for_update().get(pk=existing.pk)
                    OAuthAccountService.require_active_google_account(current)
                    if not EmailAddress.objects.filter(
                        user=current, email__iexact=current.email, verified=True
                    ).exists():
                        raise CoreAPIError(
                            "OAUTH_EMAIL_VERIFICATION_REQUIRED",
                            "Tài khoản hiện có chưa xác minh email nên không thể tự động "
                            "liên kết với Google.",
                            status_code=403,
                        )
                    if current.global_role_assignments.filter(
                        role__code__in=(GlobalRoleCode.TEACHER, GlobalRoleCode.SYSTEM_ADMIN)
                    ).exists():
                        raise CoreAPIError(
                            "OAUTH_MANUAL_LINK_REQUIRED",
                            "Tài khoản giảng viên hoặc quản trị viên không được tự động liên kết "
                            "qua Google. Vui lòng đăng nhập bằng mật khẩu để liên kết tài khoản.",
                            status_code=403,
                        )
                    if (
                        SocialAccount.objects.filter(user=current, provider="google")
                        .exclude(uid=login.account.uid)
                        .exists()
                    ):
                        raise CoreAPIError(
                            "OAUTH_ACCOUNT_ALREADY_LINKED",
                            "Bạn đã liên kết với một tài khoản Google khác.",
                            status_code=409,
                        )
                    login.user = current
                    login.save(request, connect=True)
                    audit(current, "OAUTH_LINKED", request)
                    emit_identity_user(current, IDENTITY_USER_UPDATED_EVENT)
        return login

    @staticmethod
    def validate_google_identity(sociallogin):
        if sociallogin.account.provider != "google":
            raise PermissionDenied("Hình thức đăng nhập này chưa được hỗ trợ.")
        verified = [
            address.email.lower() for address in sociallogin.email_addresses if address.verified
        ]
        if not verified:
            raise PermissionDenied("Cần email đã được xác minh trên tài khoản đăng nhập bên ngoài.")
        if sociallogin.is_existing:
            OAuthAccountService.require_active_google_account(sociallogin.user)
        elif not any(email.rpartition("@")[2].endswith(".edu.vn") for email in verified):
            raise PermissionDenied(
                "Vui lòng dùng email do trường cấp để đăng ký tài khoản sinh viên."
            )

    @staticmethod
    def register_google_student(request, sociallogin, save_social_account):
        with transaction.atomic():
            user = sociallogin.user
            user.email = User.objects.normalize_email(user.email)
            user = save_social_account()
            provider_data = sociallogin.account.extra_data
            UserProfile.objects.create(
                user=user,
                first_name=(provider_data.get("given_name") or provider_data.get("name", ""))[:100],
                last_name=provider_data.get("family_name", "")[:100],
                avatar_url=provider_data.get("picture") or None,
            )
            role = GlobalRole.objects.get(code="STUDENT")
            UserGlobalRole.objects.create(user=user, role=role)
            audit(user, "OAUTH_REGISTER", request)
            emit_identity_user(user)
            return user

    @staticmethod
    def start_authorization(request, provider, expected):
        pkce = generate_code_challenge()
        nonce = secrets.token_urlsafe(32)
        actor = request.user.pk if provider == "github" else None
        state, cookie = create_context(provider, expected, pkce.pop("code_verifier"), nonce, actor)
        if provider == "google":
            native = request._request
            app = get_adapter().get_provider(native, "google").app
            adapter = BoundGoogleAdapter(native)
            client = adapter.get_client(native, app)
            client.state = state
            url = client.get_redirect_url(
                adapter.authorize_url, ["openid", "email", "profile"], {**pkce, "nonce": nonce}
            )
        else:
            url = "https://github.com/login/oauth/authorize?" + urlencode(
                {
                    "client_id": settings.IDENTITY_GITHUB_CLIENT_ID,
                    "redirect_uri": expected,
                    "state": state,
                    "scope": "read:user",
                    **pkce,
                }
            )
        return url, cookie

    @staticmethod
    def link_github_account(request):
        record = consume_context(request, "github", actor=request.user.pk)
        proof = GitHubIdentityProofClient.exchange_identity(
            request.user.pk, request.data["code"], record
        )
        try:
            with transaction.atomic():
                user = User.objects.select_for_update().get(pk=request.user.pk)
                require_current_session(user, request.auth)
                existing = SocialAccount.objects.filter(user=user, provider="github").first()
                if existing:
                    if existing.uid != proof["github_user_id"]:
                        raise CoreAPIError(
                            "OAUTH_ACCOUNT_ALREADY_LINKED",
                            "Bạn đã liên kết với một tài khoản GitHub khác.",
                            status_code=409,
                        )
                else:
                    existing = SocialAccount.objects.create(
                        user=user,
                        provider="github",
                        uid=proof["github_user_id"],
                        extra_data={"login": proof["github_username"]},
                    )
                    user.profile.github_username = proof["github_username"]
                    user.profile.save(update_fields=("github_username", "updated_at"))
                    audit(user, "OAUTH_LINKED", request, provider="github")
                    emit_identity_user(user, IDENTITY_USER_UPDATED_EVENT)
                    emit_identity_event(
                        user,
                        "identity.oauth.github_linked",
                        {
                            "user_id": str(user.pk),
                            "github_user_id": proof["github_user_id"],
                            "github_username": proof["github_username"],
                        },
                    )
        except IntegrityError as exc:
            raise CoreAPIError(
                "OAUTH_ACCOUNT_ALREADY_LINKED",
                "Tài khoản GitHub đã được liên kết với người dùng khác.",
                status_code=409,
            ) from exc
        return {**proof, "linked_at": existing.date_joined.isoformat()}

    @staticmethod
    def unlink_account(request, provider, disconnect_account):
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=request.user.pk)
            require_current_session(user, request.auth)
            if provider == "google" and not user.has_usable_password():
                raise CoreAPIError(
                    "CANNOT_UNLINK_ONLY_AUTH_METHOD",
                    "Vui lòng đặt mật khẩu trước khi hủy liên kết Google.",
                )
            accounts = list(SocialAccount.objects.filter(user=user, provider=provider))
            for account in accounts:
                # allauth validates alternative login methods and owns the actual disconnect.
                if provider == "github":
                    emit_identity_event(
                        user,
                        "identity.oauth.github_unlinked",
                        {"user_id": str(user.pk), "github_user_id": account.uid},
                    )
                disconnect_account(account.pk)
            if provider == "google" and accounts:
                revoke_sessions(
                    user,
                    SessionRevocationReason.LOGOUT_ALL,
                    exclude_session_id=request.auth.get("session_id"),
                )
            if provider == "github":
                user.profile.github_username = None
                user.profile.save(update_fields=("github_username", "updated_at"))
            audit(user, "OAUTH_UNLINKED", request, provider=provider)
            emit_identity_user(user, IDENTITY_USER_UPDATED_EVENT)
