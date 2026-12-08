"""Composition chat mock; transcript chỉ tồn tại ở executor tạm trong API process."""

import asyncio
import logging
import re
from datetime import UTC, datetime

import httpx

from application.chat import ChatApplicationService
from application.chat_plans import ChatPlanService
from application.chat_ports import DeadLetterRecorder
from config import Settings
from models.logging_context import log_event

from .chat_context_fixtures import MockChatContextAdapter
from .chat_context_http import HttpChatContextAdapter
from .chat_execution import ChatRequestExecutor
from .chat_plans import PostgresChatPlanRepository
from .chat_runtime import AdkChatRuntime
from .notification_outbox import (
    NotificationOutboxPublisher,
    PostgresDeadLetterRecorder,
    PostgresNotificationOutbox,
)


def build_deadletter_components(
    settings: Settings, sessions
) -> tuple[DeadLetterRecorder | None, NotificationOutboxPublisher | None]:
    if not settings.notification_requests_enabled:
        return None, None
    wake_event = asyncio.Event()
    outbox = PostgresNotificationOutbox(sessions)
    recorder = PostgresDeadLetterRecorder(outbox, enabled=True, wake_event=wake_event)
    publisher = NotificationOutboxPublisher(outbox, settings, wake_event=wake_event)
    return recorder, publisher


def build_deadletter_publisher(
    settings: Settings,
    sessions,
    deadletters: DeadLetterRecorder | None = None,
) -> NotificationOutboxPublisher | None:
    if not settings.notification_requests_enabled:
        return None
    if isinstance(deadletters, PostgresDeadLetterRecorder):
        return NotificationOutboxPublisher(
            deadletters.outbox, settings, wake_event=deadletters.wake_event
        )
    outbox = PostgresNotificationOutbox(sessions)
    return NotificationOutboxPublisher(outbox, settings)


def build_chat_application(
    settings: Settings,
    sessions,
    client: httpx.AsyncClient,
    *,
    deadletters: DeadLetterRecorder | None = None,
) -> ChatApplicationService:
    if deadletters is None and settings.notification_requests_enabled:
        deadletters, _ = build_deadletter_components(settings, sessions)
    gateway = (
        MockChatContextAdapter(settings)
        if settings.mock_test
        else HttpChatContextAdapter(settings, client)
    )
    plans = ChatPlanService(
        PostgresChatPlanRepository(sessions),
        gateway,
        settings.chat_plan_ttl_seconds,
        settings.context_max_age_seconds,
        max_context_calls=settings.chat_validation_max_context_calls,
        max_context_bytes=settings.max_context_bytes,
        timeout_seconds=settings.http_timeout_seconds,
    )
    return ChatApplicationService(
        ChatRequestExecutor(AdkChatRuntime(settings), gateway),
        gateway,
        plans,
        input_ttl_seconds=settings.chat_input_ttl_seconds,
        retention_seconds=settings.chat_turn_retention_seconds,
        max_history_messages=settings.chat_max_history_messages,
        max_history_characters=settings.chat_max_history_characters,
        requests_per_minute=settings.requests_per_minute,
        max_active_per_user=settings.max_active_requests_per_user,
        deadletters=deadletters,
    )


_SQLSTATE_RE = re.compile(r"^[0-9A-Z]{5}$")
_SQLSTATE_REASONS = {
    "42P01": "undefined_table",
    "42501": "insufficient_privilege",
    "42703": "undefined_column",
}


def _database_error_reason(exc: Exception) -> str | None:
    orig = getattr(exc, "orig", None)
    code = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if not isinstance(code, str) or not _SQLSTATE_RE.fullmatch(code):
        return None
    return _SQLSTATE_REASONS.get(code, f"sqlstate:{code}")


async def maintain_chat(application: ChatApplicationService):
    logger = logging.getLogger(__name__)
    while True:
        application.prune()
        try:
            deleted = application.plans.repository.cleanup_expired(datetime.now(UTC), limit=500)
            if deleted:
                log_event(logger, logging.DEBUG, "chat_plan_cleanup", deleted=deleted, limit=500)
        except Exception as exc:
            log_event(
                logger,
                logging.WARNING,
                "chat_plan_cleanup_failed",
                exc_type=type(exc).__name__,
                reason=_database_error_reason(exc),
            )
        await asyncio.sleep(30)
