"""Validate the actor using Identity's existing user endpoint, without caller changes."""

import base64
import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

import requests
from django.conf import settings
from rest_framework.exceptions import AuthenticationFailed

from common.api_errors import IdentityUnavailable

MAX_IDENTITY_RESPONSE_BYTES = 65_536
_JWT_SEGMENT_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


def _decode_jwt_segment(segment: str) -> dict | None:
    if not segment or not _JWT_SEGMENT_PATTERN.fullmatch(segment):
        return None
    try:
        raw = base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))
        parsed = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _parse_nonzero_uuid(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = UUID(value)
    except ValueError:
        return None
    return parsed if parsed.int != 0 else None


def verified_session_key(bearer: str, *, user_id: UUID | str | None = None) -> str:
    """Derive a stable session binding key from an Identity-verified bearer.

    Callers MUST only pass a bearer already verified on the current request by
    Identity ``GET /users/me`` (RS256 signature, expiry, and live ``UserSession``
    revocation check). When the bearer is an Identity access JWT containing
    ``sub``, ``session_id``, and ``token_family`` claims, binding to those
    canonical UUIDs survives SPA access-token refreshes within the same login
    session while rejecting a new login or device session. Non-JWT or mismatched
    bearers fail closed to exact-bearer binding.
    """
    parts = bearer.split(".")
    if len(parts) == 3:
        header = _decode_jwt_segment(parts[0])
        payload = _decode_jwt_segment(parts[1])
        signature = parts[2]
        if (
            header is not None
            and payload is not None
            and signature
            and _JWT_SEGMENT_PATTERN.fullmatch(signature)
            and isinstance(header.get("alg"), str)
            and header["alg"].lower() != "none"
            and payload.get("token_type") == "access"
        ):
            sub_uuid = _parse_nonzero_uuid(payload.get("sub"))
            session_uuid = _parse_nonzero_uuid(payload.get("session_id"))
            family_uuid = _parse_nonzero_uuid(payload.get("token_family"))
            if sub_uuid is not None and session_uuid is not None and family_uuid is not None:
                if user_id is not None:
                    expected_user = _parse_nonzero_uuid(str(user_id))
                    if expected_user is None or sub_uuid != expected_user:
                        return f"bearer:{bearer}"
                return f"jwt-session:{sub_uuid}:{session_uuid}:{family_uuid}"
    return f"bearer:{bearer}"


@dataclass(frozen=True)
class Principal:
    id: UUID

    @property
    def is_authenticated(self):
        return True


class IdentityUserClient:
    def current_user(self, bearer):
        base = settings.INTEGRATION_IDENTITY_URL
        try:
            parsed = urlsplit(base)
        except ValueError as exc:
            raise IdentityUnavailable() from exc
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise IdentityUnavailable()
        try:
            with requests.get(
                base.rstrip("/") + "/users/me",
                headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
                timeout=(2, 3),
                allow_redirects=False,
                stream=True,
            ) as response:
                if response.status_code in {401, 403}:
                    raise AuthenticationFailed("Phiên đăng nhập không hợp lệ hoặc đã bị thu hồi.")
                if response.status_code != 200:
                    raise IdentityUnavailable()
                body = bytearray()
                for chunk in response.iter_content(chunk_size=4096):
                    body.extend(chunk)
                    if len(body) > MAX_IDENTITY_RESPONSE_BYTES:
                        raise IdentityUnavailable()
                payload = json.loads(body)
                if payload.get("success") is not True:
                    raise ValueError()
                user_id = UUID(payload["data"]["id"])
                if user_id.int == 0:
                    raise ValueError()
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
            raise IdentityUnavailable() from exc
        return Principal(id=user_id)
