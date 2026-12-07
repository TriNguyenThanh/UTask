"""Log có cấu trúc dạng JSON với allowlist metadata, không chứa dữ liệu nguồn."""

import json
import logging
from datetime import UTC, datetime

from models.logging_context import LOG_FIELD_ALLOWLIST, bind_request_id, request_id_context

__all__ = [
    "bind_request_id",
    "request_id_context",
    "configure_context_logging",
    "configure_service_logging",
    "ContextJsonFormatter",
    "ServiceJsonFormatter",
]

SERVICE_LOG_NAMESPACES = (
    "api",
    "application",
    "workflow",
    "context",
    "infrastructure",
    "jobs",
    "main",
)


class ContextJsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        fields = (
            "request_id",
            "provider",
            "domain",
            "target_type",
            "context_status",
            "error_code",
            "retryable",
            "duration_ms",
            "payload_bytes",
        )
        return json.dumps(
            {"event": "ai_context_fetch", **{key: getattr(record, key, None) for key in fields}},
            ensure_ascii=False,
        )


class ServiceJsonFormatter(logging.Formatter):
    """Định dạng log JSON thống nhất cho API, worker và dispatcher, chỉ giữ metadata an toàn."""

    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, "ai_event", None)
        raw_fields = getattr(record, "ai_fields", None)
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": event if isinstance(event, str) and event else record.getMessage(),
        }
        request_id = (
            raw_fields.get("request_id")
            if isinstance(raw_fields, dict)
            else request_id_context.get()
        )
        if request_id is not None:
            payload["request_id"] = request_id
        if isinstance(raw_fields, dict):
            for key, value in raw_fields.items():
                if key in LOG_FIELD_ALLOWLIST and value is not None:
                    payload[key] = value
        return json.dumps(payload, ensure_ascii=False)


def configure_context_logging() -> None:
    logger = logging.getLogger("infrastructure.context_http")
    if not any(getattr(handler, "ai_context_handler", False) for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler.ai_context_handler = True
        handler.setFormatter(ContextJsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def configure_service_logging(level: str = "INFO") -> None:
    """Cấu hình handler JSON một lần cho process AI mà không ghi đè filter bảo mật chat."""
    resolved = getattr(logging, level.strip().upper(), logging.INFO)
    root = logging.getLogger()
    if not any(getattr(handler, "ai_service_handler", False) for handler in root.handlers):
        handler = logging.StreamHandler()
        handler.ai_service_handler = True
        handler.setFormatter(ServiceJsonFormatter())
        root.addHandler(handler)
    for namespace in SERVICE_LOG_NAMESPACES:
        logging.getLogger(namespace).setLevel(resolved)
