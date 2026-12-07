import pytest
from pydantic import SecretStr

from config import Settings
from errors import ServiceError
from infrastructure.providers import build_litellm_model


def model_settings(**overrides):
    values = {
        "model": "openai/example-model",
        "jwt_issuer": "https://identity.utask.internal",
        "jwt_audience": "utask-platform",
        "identity_service_key": "test-identity-key",
        "llm_api_base": "https://llm.example.test/v1",
        "llm_api_key": "test-api-key",
        "work_service_key": "test-work-key-32-characters-for-test-only-key",
    }
    values.update(overrides)
    return Settings(**values)


def test_custom_openai_compatible_provider_is_configured_explicitly(monkeypatch):
    captured = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("infrastructure.providers.LiteLlm", FakeLiteLlm)
    model = build_litellm_model(model_settings())
    assert isinstance(model, FakeLiteLlm)
    assert captured == {
        "model": "openai/example-model",
        "api_base": "https://llm.example.test/v1",
        "api_key": "test-api-key",
        "num_retries": 2,
        "max_retries": 2,
        "response_format": {"type": "json_object"},
    }
    assert "test-api-key" not in repr(model)


def test_provider_retry_count_is_bounded_and_configurable(monkeypatch):
    captured = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("infrastructure.providers.LiteLlm", FakeLiteLlm)
    build_litellm_model(model_settings(llm_max_retries=1))
    assert captured["num_retries"] == 1
    assert captured["max_retries"] == 1


def test_model_alias_from_local_proxy_gets_openai_prefix(monkeypatch):
    captured = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("infrastructure.providers.LiteLlm", FakeLiteLlm)
    build_litellm_model(model_settings(model="gemini-3.8-flash-high"))
    assert captured["model"] == "openai/gemini-3.8-flash-high"


@pytest.mark.parametrize(
    "overrides,reason",
    [
        ({"model": None}, "AI_MODEL_REQUIRED"),
        ({"model": "openai/"}, "LITELLM_OPENAI_MODEL_REQUIRED"),
        ({"llm_api_base": None}, "AI_LLM_API_BASE_REQUIRED"),
        ({"llm_api_key": None}, "AI_LLM_API_KEY_REQUIRED"),
        ({"llm_api_key": "  "}, "AI_LLM_API_KEY_REQUIRED"),
    ],
)
def test_missing_or_unsupported_provider_configuration_fails_closed(overrides, reason):
    configuration = model_settings(**overrides)
    with pytest.raises(ServiceError) as error:
        build_litellm_model(configuration)
    assert error.value.code == "PROVIDER_UNAVAILABLE"
    assert error.value.details == {"reason": reason}
    assert not error.value.retryable


@pytest.mark.parametrize(
    "api_base,environment",
    [
        ("ftp://llm.example.test/v1", "development"),
        ("https://user:password@llm.example.test/v1", "development"),
        ("https://llm.example.test/v1?token=secret", "development"),
        ("https://llm.example.test:invalid/v1", "development"),
        ("https://llm example.test/v1", "development"),
        ("https://llm.example.test/v1#fragment", "staging"),
    ],
)
def test_custom_provider_endpoint_must_be_safe(api_base, environment):
    configuration = model_settings(llm_api_base=api_base, environment=environment)
    with pytest.raises(ServiceError) as error:
        build_litellm_model(configuration)
    assert error.value.details == {"reason": "AI_LLM_API_BASE_INVALID"}


@pytest.mark.parametrize("environment", ["development", "test", "staging", "production"])
@pytest.mark.parametrize("scheme", ["http", "https"])
def test_provider_accepts_http_and_https_in_all_environments(monkeypatch, environment, scheme):
    captured = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("infrastructure.providers.LiteLlm", FakeLiteLlm)
    endpoint = f"{scheme}://localhost:1234/v1"
    build_litellm_model(model_settings(llm_api_base=endpoint, environment=environment))
    assert captured["api_base"] == endpoint


@pytest.mark.parametrize("environment", ["development", "test", "staging", "production"])
def test_provider_accepts_docker_host_http_in_all_environments(monkeypatch, environment):
    captured = {}

    class FakeLiteLlm:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("infrastructure.providers.LiteLlm", FakeLiteLlm)
    build_litellm_model(
        model_settings(llm_api_base="http://host.docker.internal:8317/v1", environment=environment)
    )
    assert captured["api_base"] == "http://host.docker.internal:8317/v1"


def test_empty_dotenv_values_are_treated_as_unconfigured(tmp_path):
    path = tmp_path / "ai-service.env"
    path.write_text("AI_MODEL=\nAI_LLM_API_BASE=\nAI_LLM_API_KEY=\n")
    settings = Settings(_env_file=path)
    assert settings.model is None
    assert settings.llm_api_base is None
    assert settings.llm_api_key is None


def test_provider_key_uses_secret_type():
    assert isinstance(model_settings().llm_api_key, SecretStr)
