"""Doubles chat dùng chung cho các kiểm thử application và HTTP."""

import asyncio
from uuid import UUID

from fixtures.chat_plans import MemoryChatPlanRepository

from application.chat import ChatApplicationService
from application.chat_plans import ChatPlanService
from application.chat_ports import ChatExecution
from config import Settings
from errors import ServiceError
from infrastructure.chat_context_fixtures import MockChatContextAdapter
from models.chat import ChatAnswer, ChatTurnInput
from models.security import Principal

PROJECT_ID = UUID("11111111-1111-4111-8111-111111111111")
ACTOR_ID = "00000000-0000-4000-8000-000000000001"


class ChatAuthenticator:
    async def authenticate(self, bearer):
        if bearer not in {"chat-user", "chat-other"}:
            raise ServiceError("AUTHENTICATION_REQUIRED", "Phiên đăng nhập không hợp lệ.", 401)
        return Principal(ACTOR_ID if bearer == "chat-user" else "other", bearer)


class ChatExecutorDouble:
    def __init__(self, output=None, *, wait=False, error=None):
        self.output = output or ChatAnswer(
            kind="answer", message="Dự án có dữ liệu mẫu để thử nghiệm."
        )
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.wait = wait
        self.error = error
        self.calls = 0

    async def execute(self, payload, principal):
        self.calls += 1
        self.started.set()
        if self.wait:
            await self.release.wait()
        if self.error:
            raise self.error
        return ChatExecution(self.output, [])


def chat_payload(**changes):
    from uuid import uuid4

    return ChatTurnInput(
        project_id=PROJECT_ID, session_id=uuid4(), message="Dự án có những việc gì?", **changes
    )


def chat_service(executor=None, **options):
    gateway = MockChatContextAdapter(Settings(_env_file=None, environment="test", mock_test=True))
    plans = ChatPlanService(MemoryChatPlanRepository(), gateway, ttl_seconds=1800)
    return ChatApplicationService(executor or ChatExecutorDouble(), gateway, plans, **options)


async def finish_chat(service, turn_id):
    task = service.tasks.get(turn_id)
    if task:
        await asyncio.wait_for(asyncio.shield(task), timeout=5)


def create_task_action():
    from models.chat import CreateTaskAction, TaskCreateFields

    return CreateTaskAction(
        type="create_task", action_id="create_login", fields=TaskCreateFields(title="Đăng nhập")
    )
