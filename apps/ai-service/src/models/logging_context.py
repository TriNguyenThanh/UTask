"""Correlation ID và helper log metadata an toàn; không chứa credential/context."""

import logging
import traceback
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from uuid import UUID

request_id_context: ContextVar[str | None] = ContextVar("ai_request_id", default=None)

LOG_FIELD_ALLOWLIST = frozenset(
    {
        "request_id",
        "turn_id",
        "session_id",
        "project_id",
        "plan_id",
        "parent_plan_id",
        "version",
        "intent",
        "method",
        "path",
        "status_code",
        "duration_ms",
        "status",
        "error_code",
        "reason",
        "retryable",
        "exc_type",
        "frames",
        "fields",
        "domain",
        "target_type",
        "provider",
        "context_status",
        "payload_bytes",
        "model",
        "attempt",
        "retrying",
        "model_calls",
        "tool_calls",
        "tool_name",
        "output_tokens",
        "step_tokens",
        "result_kind",
        "action_id",
        "action_type",
        "action_index",
        "action_count",
        "action_types",
        "source_count",
        "history_count",
        "has_initial_target",
        "budget_kind",
        "docs_count",
        "domains",
        "deleted",
        "limit",
        "dispatched_count",
        "failed_count",
        "expired_count",
        "failure_id",
        "published_count",
    }
)


def _sanitize_log_value(value: object) -> object:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, str):
        return value[:160]
    if isinstance(value, (list, tuple, set)):
        return [_sanitize_log_value(item) for item in list(value)[:20]]
    return str(value)[:160]


def traceback_frames(error: BaseException, *, limit: int = 8) -> list[str]:
    """Trích file/line/hàm không kèm message ngoại lệ để tránh lộ credential."""
    frames = traceback.extract_tb(error.__traceback__)
    return [f"{Path(frame.filename).name}:{frame.lineno}:{frame.name}" for frame in frames[-limit:]]


def validation_locs(errors: list[dict], *, limit: int = 15) -> list[str]:
    """Chỉ lấy đường dẫn trường và kiểu lỗi schema, bỏ qua dữ liệu đầu vào."""
    items = []
    for item in errors[:limit]:
        loc = ".".join(str(part) for part in item.get("loc", ()))
        err_type = item.get("type", "validation_error")
        items.append(f"{loc}:{err_type}" if loc else str(err_type))
    return items


def log_event(logger: logging.Logger, level: int, event: str, **fields: object) -> None:
    """Ghi log có cấu trúc theo allowlist để phục vụ debug mà không lộ dữ liệu nhạy cảm."""
    safe_fields = {
        key: _sanitize_log_value(value)
        for key, value in fields.items()
        if key in LOG_FIELD_ALLOWLIST and value is not None
    }
    if "request_id" not in safe_fields:
        current = request_id_context.get()
        if current is not None:
            safe_fields["request_id"] = current
    logger.log(level, event, extra={"ai_event": event, "ai_fields": safe_fields})


@contextmanager
def bind_request_id(request_id: str):
    token = request_id_context.set(request_id)
    try:
        yield
    finally:
        request_id_context.reset(token)
