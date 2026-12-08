"""Unified RS256 JWT + live UserSession authentication for UTask Core Service."""

from uuid import UUID

from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.authentication import get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import (
    AuthenticationFailed as SimpleJWTAuthenticationFailed,
)
from rest_framework_simplejwt.exceptions import ExpiredTokenError, InvalidToken, TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.utils import get_md5_hash_password


def bearer_token(request) -> str:
    """Extract raw Bearer access token from Authorization header or validated auth token."""
    parts = get_authorization_header(request).split()
    if len(parts) == 2 and parts[0].lower() == b"bearer":
        try:
            return parts[1].decode("ascii")
        except UnicodeDecodeError:
            return ""
    auth = getattr(request, "auth", None)
    return str(auth) if auth else ""


class CoreJWTAuthentication(JWTAuthentication):
    """Verify RS256 access tokens in memory and check live UserSession revocation in PostgreSQL."""

    def get_validated_token(self, raw_token):
        expired = False
        for token_class in api_settings.AUTH_TOKEN_CLASSES:
            try:
                return token_class(raw_token)
            except ExpiredTokenError:
                expired = True
            except TokenError:
                pass
        raise InvalidToken(code="TOKEN_EXPIRED" if expired else "INVALID_TOKEN")

    def get_user(self, validated_token):
        from apps.accounts.models import UserSession

        try:
            user_id = UUID(str(validated_token[api_settings.USER_ID_CLAIM]))
            session_id = UUID(str(validated_token["session_id"]))
            family = UUID(str(validated_token["token_family"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidToken(code="INVALID_TOKEN") from exc

        session = (
            UserSession.objects.select_related("user")
            .filter(pk=session_id, user_id=user_id, token_family=family)
            .first()
        )
        if session is not None:
            user = session.user
            if api_settings.CHECK_USER_IS_ACTIVE and not user.is_active:
                raise SimpleJWTAuthenticationFailed(_("User is inactive"), code="user_inactive")
            if api_settings.CHECK_REVOKE_TOKEN and validated_token.get(
                api_settings.REVOKE_TOKEN_CLAIM
            ) != get_md5_hash_password(user.password):
                raise SimpleJWTAuthenticationFailed(
                    _("The user's password has been changed."), code="password_changed"
                )
            if session.is_revoked or session.expires_at <= timezone.now():
                raise AuthenticationFailed({"code": "TOKEN_REVOKED", "message": "Session revoked."})
            return user

        super().get_user(validated_token)
        raise AuthenticationFailed({"code": "TOKEN_REVOKED", "message": "Session revoked."})
