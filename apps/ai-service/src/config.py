"""Cấu hình AI Service: secrets/triển khai/quota từ env, fallback và URL nội bộ tại đây."""

from functools import lru_cache
from pathlib import Path
from string import Formatter
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, BeforeValidator, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_DIR = Path(__file__).resolve().parents[1]
_IN_MONOREPO = SERVICE_DIR.parent.name == "apps"
ROOT_DIR = SERVICE_DIR.parents[1] if _IN_MONOREPO else SERVICE_DIR
MOCK_DATA_DIR = ROOT_DIR / "mock-data"

WORK_TARGET_URL = "http://work-service:8000/api/v1/internal/ai/targets/{target_type}/{target_id}"


def _has_text(value: str | SecretStr | None) -> bool:
    text = value.get_secret_value() if isinstance(value, SecretStr) else value
    return bool(text and text.strip())


def _normalize_log_level(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


def valid_internal_url(template: str) -> bool:
    """Chỉ chấp nhận URL cấu hình tĩnh với hai placeholder target đã biết."""
    try:
        fields = list(Formatter().parse(template))
        if any(
            name is not None and (name not in {"target_type", "target_id"} or spec or conversion)
            for _, name, spec, conversion in fields
        ):
            return False
        raw_parts = urlsplit(template)
        parts = urlsplit(template.format(target_type="project", target_id="target"))
        return (
            not any(character.isspace() for character in template)
            and parts.scheme in {"http", "https"}
            and bool(parts.hostname)
            and (parts.port is None or 1 <= parts.port <= 65535)
            and parts.username is None
            and parts.password is None
            and not parts.query
            and not parts.fragment
            and "{" not in raw_parts.netloc
        )
    except (ValueError, KeyError, IndexError):
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AI_",
        env_file=ROOT_DIR / ".env" if _IN_MONOREPO else None,
        extra="ignore",
        populate_by_name=True,
        hide_input_in_errors=True,
        env_ignore_empty=True,
    )

    # Môi trường và cờ triển khai: cấu hình qua env Compose theo từng môi trường chạy.
    environment: Literal["development", "test", "staging", "production"] = "development"
    mock_test: bool = Field(default=False, validation_alias="MOCK_TEST")
    github_context_enabled: bool = False
    log_level: Annotated[
        Literal["DEBUG", "INFO", "WARNING", "ERROR"], BeforeValidator(_normalize_log_level)
    ] = "INFO"

    # Kết nối hạ tầng và nhà cung cấp LLM: chỉ cấp giá trị thực qua env.
    database_url: str = "postgresql+psycopg://localhost/ai_context_db"
    model: str | None = Field(default=None, min_length=1, pattern=r"^\S+$")
    llm_api_base: str | None = None
    llm_api_key: SecretStr | None = None

    # Xác thực JWT và service key nội bộ.
    jwt_issuer: str = Field(
        default="https://identity.utask.internal",
        validation_alias=AliasChoices("AI_JWT_ISSUER", "IDENTITY_JWT_ISSUER"),
    )
    jwt_audience: str = Field(
        default="utask-platform",
        validation_alias=AliasChoices("AI_JWT_AUDIENCE", "IDENTITY_JWT_AUDIENCE"),
    )
    identity_service_key: SecretStr | None = None
    work_service_key: SecretStr | None = None

    # Đường dẫn nội bộ và dữ liệu mẫu theo bố cục Docker/repo (không mapping trong Compose env).
    identity_base_url: str = "http://identity-service:8000"
    mock_data_dir: Path | None = MOCK_DATA_DIR

    # Định danh và chuẩn giao thức cố định.
    app_name: str = "utask-ai-service"
    llm_provider: Literal["litellm"] = "litellm"
    jwt_algorithm: Literal["RS256"] = "RS256"
    llm_max_retries: int = Field(default=2, ge=0, le=3)

    # Ngân sách workflow và giới hạn tiếp nhận yêu cầu (có thể ghi đè qua AI_* env).
    workflow_timeout_seconds: float = Field(default=300, gt=0, le=3600)
    requests_per_minute: int = Field(default=5, ge=1)
    max_active_requests_per_user: int = Field(default=2, ge=1)
    max_model_calls: int = Field(default=4, ge=1)
    max_context_tool_calls: int = Field(default=5, ge=0)
    max_output_tokens: int = Field(default=4000, ge=1)
    max_revisions: int = Field(default=1, ge=0, le=10)

    # Giới hạn đọc context từ các service sở hữu dữ liệu.
    http_timeout_seconds: float = Field(default=3, gt=0, le=10)
    max_context_bytes: int = Field(default=65_536, ge=1024, le=10_485_760)
    context_max_age_seconds: int = Field(default=300, ge=1)

    # Thời hạn dữ liệu chat và giới hạn lịch sử/xác minh kế hoạch.
    chat_input_ttl_seconds: int = Field(default=300, ge=1, le=3600)
    chat_turn_retention_seconds: int = Field(default=900, ge=60, le=86400)
    chat_plan_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    chat_max_history_messages: int = Field(default=20, ge=0, le=200)
    chat_max_history_characters: int = Field(default=24000, ge=0, le=500_000)
    chat_validation_max_context_calls: int = Field(default=30, ge=1, le=500)

    @model_validator(mode="after")
    def safe_configuration(self) -> "Settings":
        if not valid_internal_url(self.identity_base_url) or "{" in self.identity_base_url:
            raise ValueError("identity_base_url trong config không hợp lệ")
        if self.mock_test and self.environment not in {"development", "test"}:
            raise ValueError("MOCK_TEST chỉ được bật trong development/test")
        if not self.mock_test:
            key = self.work_service_key.get_secret_value() if self.work_service_key else ""
            if not (
                key.isascii()
                and key.isprintable()
                and key.strip() == key
                and 32 <= len(key) <= 4096
            ):
                raise ValueError("Dữ liệu thật yêu cầu AI_WORK_SERVICE_KEY hợp lệ")
        if self.environment in {"staging", "production"}:
            if not _has_text(self.jwt_issuer):
                raise ValueError("AI_JWT_ISSUER là bắt buộc")
            if not _has_text(self.jwt_audience):
                raise ValueError("AI_JWT_AUDIENCE là bắt buộc")
            if not _has_text(self.identity_service_key):
                raise ValueError("AI_IDENTITY_SERVICE_KEY là bắt buộc")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
