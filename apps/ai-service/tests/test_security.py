from datetime import UTC, datetime, timedelta

import jwt
import pytest
from conftest import identity_transport
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import ValidationError

from config import Settings, get_settings
from errors import ServiceError
from infrastructure.security import JwtAuthenticator


@pytest.fixture(scope="module")
def keypair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private, public


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid", [None, "issuer", "audience", "expired", "signature", "missing_sub"]
)
async def test_jwt_signature_identity_expiry_and_claims(keypair, invalid):
    private, public = keypair
    now = datetime.now(UTC)
    claims = {
        "sub": "00000000-0000-4000-8000-000000000001",
        "token_type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": "utask",
        "aud": "ai",
    }
    if invalid == "issuer":
        claims["iss"] = "other"
    if invalid == "audience":
        claims["aud"] = "other"
    if invalid == "expired":
        claims["exp"] = now - timedelta(seconds=1)
    if invalid == "missing_sub":
        del claims["sub"]
    signer = (
        private
        if invalid != "signature"
        else rsa.generate_private_key(public_exponent=65537, key_size=2048)
    )
    token = jwt.encode(claims, signer, algorithm="RS256")
    auth = JwtAuthenticator(
        Settings(
            jwt_issuer="utask",
            jwt_audience="ai",
            identity_service_key="test-key",
        ),
        transport=identity_transport(
            {"keys": [jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)]}
        ),
    )
    if invalid:
        with pytest.raises(ServiceError) as error:
            await auth.authenticate(token)
        assert error.value.code == "AUTHENTICATION_REQUIRED"
    else:
        principal = await auth.authenticate(token)
        assert principal.user_id == claims["sub"]
        assert principal.bearer == token
        assert token not in repr(principal)


@pytest.mark.asyncio
async def test_auth_without_configuration_fails_closed(keypair):
    authenticator = JwtAuthenticator(
        Settings(jwt_issuer=""),
        transport=identity_transport({"keys": []}),
    )
    with pytest.raises(ServiceError) as error:
        await authenticator.authenticate("anything")
    assert error.value.code == "AUTH_UNAVAILABLE"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"jwt_algorithm": "HS256"},
        {"jwt_algorithm": "ES256"},
        {"identity_base_url": "https://identity/{target_id}"},
        {"identity_base_url": "file:///etc/passwd"},
        {"workflow_timeout_seconds": 0},
        {"workflow_timeout_seconds": 3601},
    ],
)
def test_settings_disallow_unsafe_or_unsupported_configuration(kwargs):
    with pytest.raises(ValidationError):
        Settings(**kwargs)


@pytest.mark.parametrize("seconds", [31, 300, 3600])
def test_workflow_timeout_accepts_up_to_one_hour(seconds):
    assert Settings(_env_file=None).workflow_timeout_seconds == 300
    assert (
        Settings(_env_file=None, workflow_timeout_seconds=seconds).workflow_timeout_seconds
        == seconds
    )


def test_settings_are_cached(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("AI_MAX_MODEL_CALLS", "2")
    assert get_settings().max_model_calls == 2
    assert get_settings() is get_settings()
    get_settings.cache_clear()
