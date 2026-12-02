"""Composition chat mock; transcript chỉ tồn tại ở executor tạm trong API process."""

import asyncio
import logging
from datetime import UTC, datetime

from application.chat import ChatApplicationService
from application.chat_plans import ChatPlanService
from config import Settings

from .chat_context_fixtures import MockChatContextAdapter
from .chat_execution import ChatRequestExecutor
from .chat_plans import PostgresChatPlanRepository
from .chat_runtime import AdkChatRuntime


def build_chat_application(settings: Settings, sessions) -> ChatApplicationService:
    gateway = MockChatContextAdapter(settings)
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
    )


async def maintain_chat(application: ChatApplicationService):
    while True:
        application.prune()
        try:
            application.plans.repository.cleanup_expired(datetime.now(UTC), limit=500)
        except Exception:
            logging.getLogger(__name__).warning("chat_plan_cleanup_failed")
        await asyncio.sleep(30)
