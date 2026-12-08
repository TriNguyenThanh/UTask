"""Port thực thi chat: application không phụ thuộc ADK hoặc context adapter."""

from dataclasses import dataclass
from typing import Protocol

from models.chat import ChatAgentOutput, ChatTurnInput
from models.security import Principal


@dataclass(frozen=True)
class ChatExecution:
    output: ChatAgentOutput
    sources: list[dict[str, object]]


class ChatExecutor(Protocol):
    async def execute(self, payload: ChatTurnInput, principal: Principal) -> ChatExecution: ...


class DeadLetterRecorder(Protocol):
    async def record_provider_failure(
        self,
        *,
        failure_id: str,
        error_code: str,
        reference: str,
        attempts: int,
    ) -> None: ...
