"""Adapter ADK cho một lượt chat tạm, không lưu transcript qua các lượt."""

import asyncio
from collections.abc import Callable, Mapping
from contextlib import aclosing, suppress
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from google.adk.agents import LlmAgent
from google.adk.agents.invocation_context import LlmCallsLimitExceededError
from google.adk.agents.run_config import RunConfig
from google.adk.models import BaseLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.telemetry.context import ContentCapturingMode, TelemetryConfig
from google.genai import types
from pydantic import PrivateAttr, ValidationError

from config import Settings
from errors import ServiceError
from infrastructure.chat_observability import chat_log_privacy, ensure_chat_log_filters
from infrastructure.providers import build_litellm_model
from models.chat import ChatAgentOutput, ChatTurnInput
from workflow.chat import (
    ChatDocument,
    ChatEvidenceRequired,
    build_chat_instruction,
    missing_business_clarification,
    validate_chat_context,
    validate_chat_output,
)


class ChatToolPool(Protocol):
    documents: Mapping[str, ChatDocument]

    def tools(self) -> list[Callable]: ...


def _budget_error() -> ServiceError:
    return ServiceError("BUDGET_EXCEEDED", "Yêu cầu đã đạt giới hạn xử lý cho phép.", 429)


class _SanitizedChatModel(BaseLlm):
    """Chặn lỗi chứa credential trước khi SDK ghi traceback của provider."""

    _delegate: BaseLlm = PrivateAttr()
    _remember: Callable = PrivateAttr()

    def __init__(self, delegate: BaseLlm, remember: Callable):
        super().__init__(model=delegate.model)
        self._delegate = delegate
        self._remember = remember

    async def generate_content_async(self, llm_request, stream=False):
        try:
            ensure_chat_log_filters()
            async with aclosing(
                self._delegate.generate_content_async(llm_request, stream)
            ) as responses:
                async for response in responses:
                    if response.error_code:
                        raise ValueError("Provider returned an error response")
                    for part in response.content.parts or [] if response.content else []:
                        if (
                            part.function_call
                            and part.function_call.name not in llm_request.tools_dict
                        ):
                            raise ValueError("Provider called a tool outside the granted pool")
                    yield response
        except Exception:
            safe = ServiceError("PROVIDER_UNAVAILABLE", "Chưa tạo được phản hồi cho yêu cầu.", 502)
            self._remember(safe)
            raise safe from None


class AdkChatRuntime:
    def __init__(self, settings: Settings, model: BaseLlm | None = None):
        self.settings = settings
        self.model = model

    async def run(self, payload: ChatTurnInput, pool: ChatToolPool) -> ChatAgentOutput:
        with chat_log_privacy():
            return await self._run(payload, pool)

    async def _run(self, payload: ChatTurnInput, pool: ChatToolPool) -> ChatAgentOutput:
        settings = self.settings
        model_calls = tool_calls = output_tokens = 0
        output_allowance = 0
        sessions = InMemorySessionService()
        session = None
        runner = None
        terminal_error: ServiceError | None = None

        def remember(error: ServiceError):
            nonlocal terminal_error
            terminal_error = error

        def budget_exceeded():
            error = _budget_error()
            remember(error)
            return error

        async def before_model(callback_context, llm_request):
            nonlocal model_calls, output_allowance
            if model_calls >= settings.max_model_calls:
                raise budget_exceeded()
            output_allowance = settings.max_output_tokens - output_tokens
            if output_allowance <= 0:
                raise budget_exceeded()
            model_calls += 1
            llm_request.config.max_output_tokens = output_allowance

        async def after_model(callback_context, llm_response):
            nonlocal output_tokens
            usage = llm_response.usage_metadata
            # Thiếu usage phải tính toàn bộ cap, kể cả model trả function call.
            used = usage.candidates_token_count if usage else None
            output_tokens += used if used is not None and used >= 0 else output_allowance
            if output_tokens > settings.max_output_tokens:
                raise budget_exceeded()

        async def before_tool(tool, args, tool_context):
            nonlocal tool_calls
            if tool_calls >= settings.max_context_tool_calls:
                raise budget_exceeded()
            tool_calls += 1

        async def tool_error(tool, args, tool_context, error):
            safe = (
                error
                if isinstance(error, ServiceError)
                else ServiceError(
                    "CONTEXT_UNAVAILABLE", "Chưa lấy được dữ liệu cần thiết để xử lý yêu cầu.", 502
                )
            )
            remember(safe)
            raise safe from None

        try:
            async with asyncio.timeout(settings.workflow_timeout_seconds):
                telemetry = TelemetryConfig(
                    capture_message_content=ContentCapturingMode.NO_CONTENT,
                    adk_experimental_telemetry_opt_in=False,
                    experimental_features_opt_in=frozenset(),
                )
                if (
                    telemetry.should_add_content_to_logs
                    or telemetry.should_add_content_to_legacy_spans
                    or telemetry.should_add_content_to_experimental_spans
                ):
                    raise ServiceError(
                        "PROVIDER_UNAVAILABLE", "Chưa tạo được phản hồi cho yêu cầu.", 502
                    )
                agent = LlmAgent(
                    name="project_chat_agent",
                    model=_SanitizedChatModel(
                        self.model or build_litellm_model(settings), remember
                    ),
                    instruction=build_chat_instruction(payload, datetime.now(UTC)),
                    tools=pool.tools(),
                    before_model_callback=before_model,
                    after_model_callback=after_model,
                    before_tool_callback=before_tool,
                    on_tool_error_callback=tool_error,
                    generate_content_config=types.GenerateContentConfig(
                        temperature=0.2,
                        max_output_tokens=settings.max_output_tokens,
                        http_options=types.HttpOptions(
                            timeout=max(1, int(settings.workflow_timeout_seconds * 1000)),
                            retry_options=types.HttpRetryOptions(attempts=0),
                        ),
                    ),
                )
                session = await sessions.create_session(
                    app_name="utask_chat", user_id="requester", session_id=str(uuid4())
                )
                runner = Runner(app_name="utask_chat", agent=agent, session_service=sessions)
                # Lịch sử client là JSON dữ liệu, không được đưa thành role system/model.
                prompt = payload.model_dump_json()
                for attempt in range(settings.max_revisions + 1):
                    raw = ""
                    async with aclosing(
                        runner.run_async(
                            user_id=session.user_id,
                            session_id=session.id,
                            new_message=types.Content(role="user", parts=[types.Part(text=prompt)]),
                            run_config=RunConfig(
                                max_llm_calls=settings.max_model_calls, telemetry=telemetry
                            ),
                        )
                    ) as events:
                        async for event in events:
                            if event.error_code and terminal_error is None:
                                remember(
                                    ServiceError(
                                        "PROVIDER_UNAVAILABLE",
                                        "Chưa tạo được phản hồi cho yêu cầu.",
                                        502,
                                    )
                                )
                            if event.is_final_response() and event.content:
                                raw = "".join(
                                    part.text or ""
                                    for part in event.content.parts or []
                                    if not part.thought
                                )
                    if terminal_error is not None:
                        raise terminal_error
                    validate_chat_context(
                        payload, pool.documents, settings.context_max_age_seconds, datetime.now(UTC)
                    )
                    try:
                        return validate_chat_output(raw, pool.documents)
                    except ChatEvidenceRequired as error:
                        if attempt == settings.max_revisions:
                            raise ServiceError(
                                "CONTEXT_UNAVAILABLE",
                                "Chưa xác minh đủ dữ liệu để đề xuất thay đổi. "
                                "Vui lòng gửi lại yêu cầu.",
                                502,
                            ) from None
                        prompt = (
                            str(error)
                            + " Hãy dùng công cụ đọc dữ liệu cần thiết. Nếu còn thiếu thông tin "
                            "nghiệp vụ từ người dùng, trả câu hỏi làm rõ, không bịa dữ liệu."
                        )
                    except (ValidationError, ValueError) as error:
                        if attempt == settings.max_revisions:
                            if isinstance(error, ValidationError):
                                clarification = missing_business_clarification(error)
                                if clarification is not None:
                                    return clarification
                            raise ServiceError(
                                "OUTPUT_VALIDATION_FAILED",
                                "Chưa tạo được phản hồi hợp lệ. Vui lòng diễn đạt lại yêu cầu.",
                                422,
                            ) from None
                        # Không đưa raw output hay lỗi validation có dữ liệu vào prompt sửa.
                        prompt = (
                            "Phản hồi chưa đúng cấu trúc. Hãy trả duy nhất JSON theo schema đã cấp."
                        )
                raise AssertionError("Unreachable bounded revision loop")
        except TimeoutError:
            raise ServiceError(
                "WORKFLOW_TIMEOUT", "Yêu cầu vượt thời gian xử lý. Vui lòng gửi lại yêu cầu.", 504
            ) from None
        except LlmCallsLimitExceededError:
            raise _budget_error() from None
        except ServiceError:
            raise
        except Exception:
            # Không trả raw exception/context/credential, không đoán khả năng thử lại.
            raise ServiceError(
                "PROVIDER_UNAVAILABLE", "Chưa tạo được phản hồi cho yêu cầu.", 502
            ) from None
        finally:
            # Xóa transcript cả khi lỗi, timeout, hủy hoặc Runner.close thất bại.
            try:
                cleanup_limit = min(0.5, settings.workflow_timeout_seconds)
                if session is not None:
                    with suppress(Exception):
                        async with asyncio.timeout(cleanup_limit):
                            await sessions.delete_session(
                                app_name="utask_chat",
                                user_id=session.user_id,
                                session_id=session.id,
                            )
                if runner is not None:
                    with suppress(Exception):
                        async with asyncio.timeout(cleanup_limit):
                            await runner.close()
            finally:
                sessions.sessions.clear()
                sessions.user_state.clear()
                sessions.app_state.clear()
