import base64
import json
from datetime import timedelta
from uuid import uuid4

from django.utils import timezone

from infrastructure.github_app import TokenIdentity


def _b64url_json(payload: dict) -> str:
    encoded = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return encoded.rstrip(b"=").decode("ascii")


def identity_access_jwt(
    *,
    user_id,
    session_id,
    token_family,
    jti=None,
    exp=1_800_000_000,
    iat=1_799_991_000,
    alg="RS256",
    token_type="access",
    signature="rs256-signature",
):
    header = _b64url_json({"alg": alg, "typ": "JWT"})
    payload = _b64url_json(
        {
            "token_type": token_type,
            "sub": str(user_id),
            "session_id": str(session_id),
            "token_family": str(token_family),
            "jti": jti or uuid4().hex,
            "exp": exp,
            "iat": iat,
        }
    )
    return f"{header}.{payload}.{signature}"


def token_identity(
    github_user_id="123", github_username="Octo", access_token="ghu_test", refresh_token="ghr_test"
):
    return TokenIdentity(
        access_token,
        refresh_token,
        timezone.now() + timedelta(hours=8),
        timezone.now() + timedelta(days=180),
        github_user_id,
        github_username,
    )
