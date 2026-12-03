"""Secrets/giá trị triển khai từ env; cấu hình ổn định dùng mặc định tại đây."""

from functools import lru_cache
from pathlib import Path
from string import Formatter
from typing import Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

ROOT_DIR = (Path(__file__).resolve().parents[1] / "../..").resolve()
WORK_CONTEXT_PAIRS = frozenset(
    f"{target}:{domain}"
    for target in ("project", "task", "sprint")
    for domain in ("project", "team", "progress")
) | {"task:task"}


def valid_internal_url(template: str) -> bool:
    """Chỉ chấp nhận URL cấu hình tĩnh với hai placeholder target đã biết."""
    try:
        fields = list(Formatter().parse(template))
        if any(
            name is not None and (name not in {"target_type", "target_id"} or spec or conversion)
            for _, name, spec, conversion in fields
        ):
            return False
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
            and "{" not in urlsplit(template).netloc
        )
    except (ValueError, KeyError, IndexError):
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AI_",
        env_file=ROOT_DIR / ".env",
        extra="ignore",
        populate_by_name=True,
        hide_input_in_errors=True,
        env_ignore_empty=True,
    )

    # Môi trường và cờ triển khai: thay đổi theo nơi chạy hoặc đợt bật tính năng.
    environment: Literal["development", "test", "staging", "production"] = "development"
    mock_test: bool = Field(default=False, validation_alias="MOCK_TEST")
    work_service_auth_enabled: bool = False
    github_context_enabled: bool = False
    chat_enabled: bool = False
    mock_data_dir: Path | None = None

    # Kết nối và credential: chỉ đặt giá trị thực trong .env/process environment.
    database_url: str = "postgresql+psycopg://localhost/ai_context_db"
    broker_url: str = "redis://localhost:6379/0"
    model: str | None = Field(default=None, min_length=1, pattern=r"^\S+$")
    llm_api_key: SecretStr | None = None
    llm_api_base: str | None = None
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
    integration_service_key: SecretStr | None = None
    chat_verify_service_key: SecretStr | None = None

    # URL nội bộ theo contract, quản lý tại đây thay vì .env.
    identity_base_url: str = "http://identity-service:8000"
    authorization_urls: dict[str, str] = Field(
        default_factory=lambda: {
            target: (
                "http://work-service:8000/api/v1/internal/ai/targets/"
                "{target_type}/{target_id}/authorize"
            )
            for target in ("project", "task", "sprint")
        }
    )
    context_urls: dict[str, str] = Field(
        default_factory=lambda: {
            pair: (
                "http://work-service:8000/api/v1/internal/ai/targets/"
                "{target_type}/{target_id}/contexts/" + pair.split(":")[1]
            )
            for pair in sorted(WORK_CONTEXT_PAIRS)
        }
    )

    # Cấu hình ổn định, được quản lý cùng source; không lặp lại trong env Compose.
    app_name: str = "utask-ai-service"
    llm_provider: Literal["litellm"] = "litellm"
    jwt_algorithm: str = "RS256"

    # Ngân sách workflow và giới hạn tiếp nhận yêu cầu.
    sync_timeout_seconds: float = Field(default=10, gt=0, le=10)
    workflow_timeout_seconds: float = Field(default=300, gt=0, le=300)
    poll_interval_seconds: float = Field(default=0.1, gt=0)
    requests_per_minute: int = Field(default=5, ge=1)
    max_active_requests_per_user: int = Field(default=2, ge=1)
    max_model_calls: int = Field(default=4, ge=1)
    max_context_tool_calls: int = Field(default=5, ge=0)
    max_output_tokens: int = Field(default=4000, ge=1)
    max_revisions: int = Field(default=1, ge=0, le=3)

    # Giới hạn đọc context từ các service sở hữu dữ liệu.
    http_timeout_seconds: float = Field(default=3, gt=0, le=10)
    max_context_bytes: int = Field(default=65_536, ge=1024, le=65_536)
    context_max_age_seconds: int = Field(default=300, ge=1)

    # Giao job, tiếp nhận kết quả và dọn dữ liệu hết hạn.
    completion_reconcile_seconds: float = Field(default=5, gt=0)
    queue_timeout_seconds: float = Field(default=300, gt=0)
    max_dispatch_attempts: int = Field(default=8, ge=1)
    dispatch_lease_seconds: float = Field(default=10, gt=0)
    dispatch_interval_seconds: float = Field(default=1, gt=0)
    redelivery_seconds: float = Field(default=15, gt=0)
    terminal_retention_days: int = Field(default=30, gt=0)
    retention_batch_size: int = Field(default=500, gt=0, le=500)
    retention_interval_seconds: float = Field(default=3600, gt=0)

    # Thời hạn dữ liệu chat và giới hạn lịch sử/xác minh kế hoạch.
    chat_input_ttl_seconds: int = Field(default=300, ge=1, le=300)
    chat_turn_retention_seconds: int = Field(default=900, ge=60, le=3600)
    chat_plan_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    chat_max_history_messages: int = Field(default=20, ge=0, le=40)
    chat_max_history_characters: int = Field(default=24000, ge=0, le=64000)
    chat_validation_max_context_calls: int = Field(default=30, ge=1, le=100)

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Bỏ qua biến URL cũ trước khi nguồn env giải mã các map JSON."""
        for source in (env_settings, dotenv_settings):
            if isinstance(source, EnvSettingsSource):
                config_names = {
                    f"{source.env_prefix}{name}".casefold()
                    for name in ("identity_base_url", "authorization_urls", "context_urls")
                }
                source.env_vars = {
                    name: value
                    for name, value in source.env_vars.items()
                    if name.casefold() not in config_names
                }
        return init_settings, env_settings, dotenv_settings, file_secret_settings

    @model_validator(mode="after")
    def safe_configuration(self) -> "Settings":
        if self.jwt_algorithm != "RS256":
            raise ValueError("Chỉ hỗ trợ access token RS256 như Work Service")
        if not valid_internal_url(self.identity_base_url) or "{" in self.identity_base_url:
            raise ValueError("identity_base_url trong config không hợp lệ")
        if self.mock_test and self.environment not in {"development", "test"}:
            raise ValueError("MOCK_TEST chỉ được bật trong development/test")
        if self.mock_data_dir is not None and (
            not self.mock_test or self.environment not in {"development", "test"}
        ):
            raise ValueError(
                "AI_MOCK_DATA_DIR chỉ được dùng khi bật MOCK_TEST trong development/test"
            )
        if self.chat_enabled and not self.mock_test:
            raise ValueError("Chat hiện yêu cầu MOCK_TEST trong development/test")
        templates = [*self.authorization_urls.values(), *self.context_urls.values()]
        if any(not valid_internal_url(template) for template in templates):
            raise ValueError("URL nội bộ hoặc placeholder không hợp lệ")
        if self.environment in {"staging", "production"}:
            if not self.jwt_issuer or not self.jwt_issuer.strip():
                raise ValueError("AI_JWT_ISSUER là bắt buộc")
            if not self.jwt_audience or not self.jwt_audience.strip():
                raise ValueError("AI_JWT_AUDIENCE là bắt buộc")
            if (
                not self.identity_service_key
                or not self.identity_service_key.get_secret_value().strip()
            ):
                raise ValueError("AI_IDENTITY_SERVICE_KEY là bắt buộc")
            if self.work_service_auth_enabled and (
                not self.work_service_key or not self.work_service_key.get_secret_value().strip()
            ):
                raise ValueError("AI_WORK_SERVICE_KEY là bắt buộc")
            if not {"project", "task", "sprint"} <= self.authorization_urls.keys():
                raise ValueError("Thiếu URL authorize cho project/task/sprint")
            if not WORK_CONTEXT_PAIRS <= self.context_urls.keys():
                raise ValueError("Thiếu URL context Work theo target/domain")
            if self.github_context_enabled and (
                not self.context_urls.get("project:github_activity")
                or not self.integration_service_key
                or not self.integration_service_key.get_secret_value().strip()
            ):
                raise ValueError("GitHub context cần URL Integration và AI_INTEGRATION_SERVICE_KEY")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
