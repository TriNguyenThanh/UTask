"""Lắp agent với domain tools; dữ liệu context không đi vào persistence."""

from application.chat_ports import ChatExecution
from context.chat_tools import ChatContextToolPool
from models.chat import ChatTurnInput
from models.security import Principal


class ChatRequestExecutor:
    def __init__(self, runtime, gateway):
        self.runtime, self.gateway = runtime, gateway

    async def execute(self, payload: ChatTurnInput, principal: Principal) -> ChatExecution:
        pool = ChatContextToolPool(
            self.gateway,
            principal,
            payload.project_id,
            self.runtime.settings.max_context_tool_calls,
            github_enabled=(
                self.runtime.settings.github_context_enabled and self.runtime.settings.mock_test
            ),
        )
        if self.runtime.settings.max_context_tool_calls > 0:
            await pool.get_project_context()
        if payload.initial_target:
            fetch_target = (
                pool.get_task_context
                if payload.initial_target.type == "task"
                else pool.get_sprint_context
            )
            await fetch_target(str(payload.initial_target.id))
        output = await self.runtime.run(payload, pool)
        return ChatExecution(
            output=output,
            sources=[
                {
                    "domain": doc.domain,
                    "as_of": doc.as_of.isoformat(),
                    "source_version": doc.source_version,
                    "status": doc.status,
                    "warning": doc.warning,
                }
                for doc in pool.documents.values()
            ],
        )
