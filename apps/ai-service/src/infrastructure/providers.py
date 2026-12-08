"""Khởi tạo model LLM dùng trong hội thoại."""

from urllib.parse import urlsplit

from google.adk.models.lite_llm import LiteLlm

from config import Settings
from errors import failure


def build_litellm_model(settings: Settings) -> LiteLlm:
    """Tạo model qua custom OpenAI-compatible endpoint; không chọn provider ngầm."""
    if not settings.model:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_MODEL_REQUIRED"}
        error.report_deadletter = True
        raise error
    model_name = settings.model.removeprefix("openai/")
    if not model_name:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "LITELLM_OPENAI_MODEL_REQUIRED"}
        error.report_deadletter = True
        raise error
    if not settings.llm_api_base:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_LLM_API_BASE_REQUIRED"}
        error.report_deadletter = True
        raise error
    try:
        parsed_base = urlsplit(settings.llm_api_base)
        valid_base = (
            not any(character.isspace() for character in settings.llm_api_base)
            and parsed_base.scheme in {"http", "https"}
            and bool(parsed_base.hostname)
            and (parsed_base.port is None or 1 <= parsed_base.port <= 65535)
            and parsed_base.username is None
            and parsed_base.password is None
            and parsed_base.query == ""
            and parsed_base.fragment == ""
        )
    except ValueError:
        valid_base = False
    if not valid_base:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_LLM_API_BASE_INVALID"}
        error.report_deadletter = True
        raise error
    if not settings.llm_api_key or not settings.llm_api_key.get_secret_value().strip():
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_LLM_API_KEY_REQUIRED"}
        error.report_deadletter = True
        raise error
    return LiteLlm(
        model=f"openai/{model_name}",
        api_base=settings.llm_api_base,
        api_key=settings.llm_api_key.get_secret_value(),
        num_retries=settings.llm_max_retries,
        max_retries=settings.llm_max_retries,
        response_format={"type": "json_object"},
    )
