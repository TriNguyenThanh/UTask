import json
import os

import jwt
import pytest
from conftest import identity_transport
from dotenv import dotenv_values
from pydantic import ValidationError

from config import Settings
from infrastructure.chat_context_fixtures import MockChatContextAdapter
from scripts.setup_mock import main, prepare_mock_environment


@pytest.mark.parametrize("environment", ["development", "test"])
def test_mock_mode_is_allowed_only_in_local_environments(environment):
    settings = Settings(environment=environment, mock_test=True)
    assert isinstance(MockChatContextAdapter(settings), MockChatContextAdapter)


@pytest.mark.parametrize("environment", ["staging", "production", "invalid"])
def test_mock_mode_rejects_non_local_environments(environment):
    with pytest.raises(ValidationError):
        Settings(environment=environment, mock_test=True)


def test_environment_flags_and_secret_error_redaction(tmp_path, monkeypatch):
    path = tmp_path / "ai-service.env"
    path.write_text("AI_ENVIRONMENT=development\nMOCK_TEST=TRUE\n")
    assert Settings(_env_file=path).mock_test
    monkeypatch.setenv("MOCK_TEST", "false")
    assert not Settings(_env_file=path).mock_test
    monkeypatch.setenv("MOCK_TEST", "invalid")
    with pytest.raises(ValidationError):
        Settings(_env_file=path)
    with pytest.raises(ValidationError) as error:
        Settings(environment="production", mock_test=True, llm_api_key="sensitive-key")
    assert "sensitive-key" not in str(error.value)


@pytest.mark.parametrize("legacy_db_password", [None, "legacy-db-password"])
async def test_setup_and_refresh_preserve_secrets_and_issue_valid_jwt(tmp_path, legacy_db_password):
    from infrastructure.security import JwtAuthenticator

    (tmp_path / ".env").write_text(
        "AI_LLM_API_KEY=existing-key\nGOOGLE_API_KEY=legacy-key\nOTHER_SECRET=keep\n"
        "POSTGRES_PASSWORD=existing-db-password\n"
        + (f"AI_DB_PASSWORD={legacy_db_password}\n" if legacy_db_password else "")
    )
    config = tmp_path / "infra/env/ai-service.env"
    config.parent.mkdir(parents=True)
    mapping = "AI_ENVIRONMENT=${AI_ENVIRONMENT:-development}\nMOCK_TEST=${MOCK_TEST:-false}\n"
    config.write_text(mapping)
    prepare_mock_environment(tmp_path)
    before = dotenv_values(tmp_path / ".env")
    assert "AI_CREDENTIAL_KEY" not in before
    assert before.get("AI_DB_PASSWORD") == legacy_db_password
    settings = Settings(_env_file=tmp_path / ".env", identity_service_key="test-key")
    assert settings.mock_test
    assert settings.jwt_issuer == "utask-local-mock"
    token_path = tmp_path / ".env.mock/mock-owner.jwt"
    assert (
        await JwtAuthenticator(
            settings,
            transport=identity_transport(
                json.loads((tmp_path / ".env.mock/jwks.json").read_text())
            ),
        ).authenticate(token_path.read_text().strip())
    ).user_id == "00000000-0000-4000-8000-000000000001"
    assert (
        jwt.decode(token_path.read_text().strip(), options={"verify_signature": False})[
            "token_type"
        ]
        == "access"
    )
    with pytest.raises(FileExistsError):
        prepare_mock_environment(tmp_path)
    before_jwks = (tmp_path / ".env.mock/jwks.json").read_text()
    prepare_mock_environment(tmp_path, refresh=True)
    after = dotenv_values(tmp_path / ".env")
    for key in [
        "AI_LLM_API_KEY",
        "GOOGLE_API_KEY",
        "POSTGRES_PASSWORD",
        "OTHER_SECRET",
    ]:
        assert before[key] == after[key]
    assert "AI_CREDENTIAL_KEY" not in after
    assert after.get("AI_DB_PASSWORD") == legacy_db_password
    assert before_jwks != (tmp_path / ".env.mock/jwks.json").read_text()
    assert config.read_text() == mapping
    if os.name != "nt":
        assert (tmp_path / ".env").stat().st_mode & 0o777 == 0o600
        assert (tmp_path / ".env.mock").stat().st_mode & 0o777 == 0o700
        assert all(
            path.stat().st_mode & 0o777 == 0o600 for path in (tmp_path / ".env.mock").iterdir()
        )


@pytest.mark.parametrize("hours", [0, 25])
def test_setup_rejects_invalid_expiry_without_writing(tmp_path, hours):
    with pytest.raises(ValueError):
        prepare_mock_environment(tmp_path, token_hours=hours)
    assert not (tmp_path / ".env").exists()


def test_setup_does_not_modify_production_or_existing_public_key(tmp_path):
    config = tmp_path / ".env"
    config.write_text("AI_ENVIRONMENT=production\nOTHER_SECRET=keep\n")
    with pytest.raises(ValidationError):
        prepare_mock_environment(tmp_path)
    assert config.read_text() == "AI_ENVIRONMENT=production\nOTHER_SECRET=keep\n"
    assert not (tmp_path / ".env.mock").exists()
    config.write_text("AI_ENVIRONMENT=development\nAI_JWT_PUBLIC_KEY=existing\n")
    with pytest.raises(FileExistsError):
        prepare_mock_environment(tmp_path)
    assert config.read_text() == "AI_ENVIRONMENT=development\nAI_JWT_PUBLIC_KEY=existing\n"


def test_setup_cli_uses_repo_root_and_protects_existing_keys(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("scripts.setup_mock.ROOT_DIR", tmp_path)
    monkeypatch.setattr("sys.argv", ["setup_mock"])
    main()
    assert str(tmp_path / ".env") in capsys.readouterr().out
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 1
    assert "Không tạo được" in capsys.readouterr().err


@pytest.mark.parametrize("environment", ["staging", "production"])
@pytest.mark.parametrize(
    "overrides",
    [
        {"jwt_issuer": None},
        {"jwt_issuer": " "},
        {"jwt_audience": None},
        {"jwt_audience": " "},
        {"identity_service_key": None},
        {"identity_service_key": " "},
    ],
)
def test_deployed_environments_reject_missing_auth_configuration(environment, overrides):
    with pytest.raises(ValidationError):
        Settings(**({"environment": environment, "identity_service_key": "test-key"} | overrides))


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_deployed_environments_accept_complete_auth_configuration(environment, monkeypatch):
    monkeypatch.delenv("AI_CREDENTIAL_KEY", raising=False)
    settings = Settings(
        environment=environment,
        identity_service_key="test-key",
        work_service_key="valid-work-service-key-for-production-test",
    )
    assert "credential_key" not in type(settings).model_fields
    assert settings.environment == environment
    assert settings.jwt_issuer == "https://identity.utask.internal"
    assert settings.jwt_audience == "utask-platform"
    assert settings.identity_base_url == "http://identity-service:8000"
    assert settings.work_service_key is not None


@pytest.mark.parametrize("environment", ["development", "test", "staging", "production"])
@pytest.mark.parametrize("key", [None, "", " ", "short", "é" * 32, "x" * 4097, " " + "x" * 32])
def test_real_context_requires_valid_shared_key_in_every_environment(environment, key):
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            environment=environment,
            identity_service_key="test-identity-key",
            work_service_key=key,
        )


def test_mock_context_does_not_require_remote_credentials():
    config = Settings(_env_file=None, environment="test", mock_test=True, work_service_key=None)
    assert config.work_service_key is None


def test_quota_and_limit_settings_load_from_dotenv_and_validate_bounds(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "AI_WORKFLOW_TIMEOUT_SECONDS=600\n"
        "AI_CHAT_INPUT_TTL_SECONDS=600\n"
        "AI_REQUESTS_PER_MINUTE=30\n"
        "AI_MAX_ACTIVE_REQUESTS_PER_USER=4\n"
        "AI_MAX_MODEL_CALLS=20\n"
        "AI_MAX_CONTEXT_TOOL_CALLS=25\n"
        "AI_MAX_OUTPUT_TOKENS=32000\n"
        "AI_MAX_REVISIONS=10\n"
        "AI_MAX_CONTEXT_BYTES=10485760\n"
        "AI_CHAT_MAX_HISTORY_MESSAGES=200\n"
        "AI_CHAT_MAX_HISTORY_CHARACTERS=500000\n"
        "AI_CHAT_VALIDATION_MAX_CONTEXT_CALLS=500\n"
    )
    loaded = Settings(_env_file=env_file, mock_test=True, environment="test")
    assert loaded.workflow_timeout_seconds == 600
    assert loaded.chat_input_ttl_seconds == 600
    assert loaded.requests_per_minute == 30
    assert loaded.max_active_requests_per_user == 4
    assert loaded.max_model_calls == 20
    assert loaded.max_context_tool_calls == 25
    assert loaded.max_output_tokens == 32000
    assert loaded.max_revisions == 10
    assert loaded.max_context_bytes == 10_485_760
    assert loaded.chat_max_history_messages == 200
    assert loaded.chat_max_history_characters == 500_000
    assert loaded.chat_validation_max_context_calls == 500

    for invalid in (
        {"workflow_timeout_seconds": 3601},
        {"chat_input_ttl_seconds": 3601},
        {"max_context_bytes": 1023},
        {"max_context_bytes": 10_485_761},
        {"max_model_calls": 0},
        {"max_output_tokens": 0},
        {"requests_per_minute": 0},
        {"max_active_requests_per_user": 0},
        {"max_revisions": 11},
        {"chat_max_history_messages": 201},
        {"chat_max_history_characters": 500_001},
        {"chat_validation_max_context_calls": 501},
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, environment="test", mock_test=True, **invalid)


def test_notification_requests_kafka_settings_validation_and_secret_redaction():
    defaults = Settings(_env_file=None, environment="test", mock_test=True)
    assert defaults.notification_requests_enabled is False
    assert defaults.notification_requests_topic == "utask.notification.requests"

    with pytest.raises(ValidationError) as sasl_error:
        Settings(
            _env_file=None,
            environment="test",
            mock_test=True,
            notification_requests_enabled=True,
            kafka_security_protocol="SASL_SSL",
            kafka_sasl_mechanism="PLAIN",
            kafka_sasl_username="ai-user",
            kafka_sasl_password=None,
        )
    assert "ai-user" not in str(sasl_error.value)

    for invalid in (
        {"notification_requests_topic": "bad topic"},
        {"kafka_security_protocol": "INVALID"},
        {"kafka_security_protocol": "SASL_SSL", "kafka_sasl_mechanism": "BAD"},
    ):
        with pytest.raises(ValidationError):
            Settings(
                _env_file=None,
                environment="test",
                mock_test=True,
                notification_requests_enabled=True,
                **invalid,
            )

    configured = Settings(
        _env_file=None,
        environment="test",
        mock_test=True,
        notification_requests_enabled=True,
        kafka_security_protocol="SASL_SSL",
        kafka_sasl_mechanism="SCRAM-SHA-256",
        kafka_sasl_username="ai-user",
        kafka_sasl_password="super-secret-kafka-password",
    )
    assert "super-secret-kafka-password" not in repr(configured)
