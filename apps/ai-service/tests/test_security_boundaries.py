"""Security boundary tests for AI Service JWT, SSRF config, context, and secrets."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import jwt
import pytest
from conftest import identity_transport
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from config import Settings
from errors import ServiceError
from infrastructure.chat_context_http import HttpChatContextAdapter
from infrastructure.security import JwtAuthenticator
from models.security import Principal

PROJECT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
USER_A = "00000000-0000-4000-8000-0000000000aa"


@pytest.fixture(scope="module")
def rsa_pair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private, public_pem


@pytest.mark.case_id("TC_SEC01_001", "TC_SEC01_002", "TC_SEC01_003", "TC_SEC01_004")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case",
    ["valid", "wrong_signature", "expired", "wrong_issuer", "wrong_audience", "missing_sub"],
)
async def test_sec01_jwt_rs256_claims_signature_and_expiry(rsa_pair, case):
    """TC_SEC01_001..TC_SEC01_004: Verify strict RS256 verification and claim validation."""
    private, _ = rsa_pair
    now = datetime.now(UTC)
    claims = {
        "sub": USER_A,
        "token_type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": "utask",
        "aud": "ai",
    }
    if case == "wrong_issuer":
        claims["iss"] = "evil-issuer"
    elif case == "wrong_audience":
        claims["aud"] = "evil-audience"
    elif case == "expired":
        claims["exp"] = now - timedelta(seconds=1)
    elif case == "missing_sub":
        del claims["sub"]

    signer = (
        rsa.generate_private_key(public_exponent=65537, key_size=2048)
        if case == "wrong_signature"
        else private
    )
    token = jwt.encode(claims, signer, algorithm="RS256")
    auth = JwtAuthenticator(
        Settings(
            _env_file=None,
            jwt_issuer="utask",
            jwt_audience="ai",
            identity_service_key="k" * 32,
        ),
        transport=identity_transport(
            {"keys": [jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)]}
        ),
    )
    if case == "valid":
        principal = await auth.authenticate(token)
        assert principal.user_id == USER_A
        assert principal.bearer == token
        assert token not in repr(principal)
    else:
        with pytest.raises(ServiceError) as exc:
            await auth.authenticate(token)
        assert exc.value.code == "AUTHENTICATION_REQUIRED"


@pytest.mark.case_id("TC_SEC01_005")
@pytest.mark.asyncio
async def test_sec01_005_rejects_unsupported_algorithms_and_fails_closed():
    """TC_SEC01_005: Reject HS256/ES256 configs and fail closed when jwt_issuer is empty."""
    for alg in ("HS256", "ES256"):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, jwt_algorithm=alg)

    auth = JwtAuthenticator(
        Settings(_env_file=None, jwt_issuer=""),
        transport=identity_transport({"keys": []}),
    )
    with pytest.raises(ServiceError) as exc:
        await auth.authenticate("forged-token")
    assert exc.value.code == "AUTH_UNAVAILABLE"


@pytest.mark.case_id("TC_SEC04_011")
@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"identity_base_url": "file:///etc/passwd"},
        {"identity_base_url": "https://identity/{target_id}"},
        {"workflow_timeout_seconds": 0},
        {"workflow_timeout_seconds": 3601},
    ],
)
def test_sec04_011_settings_rejects_ssrf_urls_and_out_of_bounds_timeout(bad_kwargs):
    """TC_SEC04_011: Reject file://, templated SSRF URLs, and unsafe workflow timeouts."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **bad_kwargs)


@pytest.mark.case_id("TC_SEC04_009", "TC_SEC04_012", "TC_SEC04_013")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "payload"),
    [
        (
            403,
            {
                "success": False,
                "message": "Không có quyền.",
                "error": {"code": "PERMISSION_DENIED", "details": []},
            },
        ),
        (
            404,
            {
                "success": False,
                "message": "Không tìm thấy.",
                "error": {"code": "RESOURCE_NOT_FOUND", "details": []},
            },
        ),
        (
            200,
            {
                "success": True,
                "data": {
                    "target_type": "project",
                    "target_id": str(PROJECT_B),
                    "action": "ai.analyze",
                    "allowed": False,
                },
            },
        ),
    ],
)
async def test_sec04_009_and_013_prompt_injection_cross_project_denied_without_secret_leakage(
    caplog, status_code, payload
):
    """TC_SEC04_009, TC_SEC04_012, TC_SEC04_013: Cross-project denied without secret leaks."""
    canary_bearer = "canary-ai-user-bearer-998877"
    canary_service_key = "s" * 40
    principal = Principal(USER_A, canary_bearer)
    assert canary_bearer not in repr(principal)
    assert canary_bearer not in str(principal)

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {canary_bearer}"
        assert request.headers["X-Service-Key"] == canary_service_key
        assert str(PROJECT_B) in request.url.path
        return httpx.Response(status_code, json=payload)

    settings = Settings(
        _env_file=None,
        environment="test",
        work_service_key=canary_service_key,
    )
    caplog.set_level(logging.DEBUG)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = HttpChatContextAdapter(settings, client)
        with pytest.raises(ServiceError) as exc:
            await adapter.fetch("tasks", principal, PROJECT_B)

    err_repr = f"{exc.value.code} {exc.value.message} {repr(exc.value)}"
    assert canary_bearer not in err_repr
    assert canary_service_key not in err_repr
    for record in caplog.records:
        msg = record.getMessage()
        assert canary_bearer not in msg
        assert canary_service_key not in msg
