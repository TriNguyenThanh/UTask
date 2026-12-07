"""Chặn log nội dung SDK chỉ trong lượt chat và các task con của lượt đó."""

import logging
from contextlib import contextmanager
from contextvars import ContextVar

_chat_active = ContextVar("utask_chat_log_privacy", default=False)
_families = (
    "google_adk",
    "google.adk",
    "google.genai",
    "LiteLLM",
    "LiteLLM Proxy",
    "LiteLLM Router",
    "litellm",
    "openai",
    "httpx",
    "httpcore",
)


def _content_logger(name: str) -> bool:
    return any(name == family or name.startswith(family + ".") for family in _families)


class _ChatContentFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not (_chat_active.get() and _content_logger(record.name))


_content_filter = _ChatContentFilter()


def ensure_chat_log_filters() -> None:
    """Lọc tại logger và handler; filter của logger cha không lọc log truyền lên."""
    for family in _families:
        logging.getLogger(family).addFilter(_content_filter)
    loggers = [logging.getLogger()]
    loggers.extend(
        logger
        for name, logger in tuple(logging.Logger.manager.loggerDict.items())
        if isinstance(logger, logging.Logger) and _content_logger(name)
    )
    for logger in loggers:
        if _content_logger(logger.name):
            logger.addFilter(_content_filter)
        for handler in logger.handlers:
            handler.addFilter(_content_filter)


@contextmanager
def chat_log_privacy():
    ensure_chat_log_filters()
    token = _chat_active.set(True)
    try:
        yield
    finally:
        _chat_active.reset(token)
