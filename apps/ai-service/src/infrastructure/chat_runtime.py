"""Adapter ADK cho một lượt chat tạm, không lưu transcript qua các lượt."""

import asyncio
import json
import logging
from collections.abc import Callable, Mapping
from contextlib import aclosing, suppress
from datetime import UTC, datetime
from time import monotonic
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
from errors import ServiceError, failure, plan_invalid_message
from infrastructure.chat_observability import chat_log_privacy, ensure_chat_log_filters
from infrastructure.providers import build_litellm_model
from models.chat import ChatAgentOutput, ChatTurnInput
from models.logging_context import log_event, validation_locs
from workflow.chat import (
    ChatDocument,
    ChatEvidenceRequired,
    ChatPlanValidationError,
    build_chat_instruction,
    missing_business_clarification,
    sanitize_unverified_clarification,
    schema_revision_instruction,
    validate_chat_context,
    validate_chat_output,
)

logger = logging.getLogger(__name__)
_PROVIDER_UNAVAILABLE_MESSAGE = "Chưa tạo được phản hồi cho yêu cầu."
_ALLOWED_CHAT_TOOLS = frozenset(
    {
        "get_project_context",
        "search_tasks",
        "get_task_context",
        "get_team_context",
        "get_progress_context",
        "list_sprints",
        "get_sprint_context",
        "get_comments_context",
        "get_action_permissions",
        "get_development_context",
    }
)


class ChatToolPool(Protocol):
    documents: Mapping[str, ChatDocument]

    def tools(self) -> list[Callable]: ...


def _budget_error() -> ServiceError:
    return failure("BUDGET_EXCEEDED", 422)


_TRANSIENT_PROVIDER_STATUSES = frozenset({429, 502, 503, 504})
_TRANSIENT_PROVIDER_CODES = frozenset(
    {"429", "502", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE"}
)


class _SanitizedChatModel(BaseLlm):
    """Chặn lỗi chứa credential trước khi SDK ghi traceback của provider."""

    _delegate: BaseLlm = PrivateAttr()
    _remember: Callable = PrivateAttr()

    def __init__(self, delegate: BaseLlm, remember: Callable):
        super().__init__(model=delegate.model)
        self._delegate = delegate
        self._remember = remember

    async def generate_content_async(self, llm_request, stream=False):
        transient_error = False
        report_deadletter = False
        try:
            ensure_chat_log_filters()
            async with aclosing(
                self._delegate.generate_content_async(llm_request, stream)
            ) as responses:
                async for response in responses:
                    if response.error_code:
                        transient_error = str(response.error_code) in _TRANSIENT_PROVIDER_CODES
                        report_deadletter = True
                        log_event(
                            logger,
                            logging.WARNING,
                            "chat_provider_error",
                            reason="provider_response_error",
                            retryable=transient_error,
                        )
                        raise ValueError("Provider returned an error response")
                    for part in response.content.parts or [] if response.content else []:
                        if (
                            part.function_call
                            and part.function_call.name not in llm_request.tools_dict
                        ):
                            log_event(
                                logger,
                                logging.WARNING,
                                "chat_provider_error",
                                reason="disallowed_tool_call",
                            )
                            raise ValueError("Provider called a tool outside the granted pool")
                    yield response
        except ValueError:
            safe = ServiceError(
                "PROVIDER_UNAVAILABLE",
                _PROVIDER_UNAVAILABLE_MESSAGE,
                502,
                retryable=transient_error,
                report_deadletter=report_deadletter,
            )
            self._remember(safe)
            raise safe from None
        except Exception as exc:
            status_code = getattr(exc, "status_code", None)
            clean_status = status_code if type(status_code) is int else None
            is_transient = clean_status in _TRANSIENT_PROVIDER_STATUSES
            log_event(
                logger,
                logging.WARNING,
                "chat_provider_error",
                reason="provider_exception",
                exc_type=type(exc).__name__,
                status_code=clean_status,
                retryable=is_transient,
            )
            safe = ServiceError(
                "PROVIDER_UNAVAILABLE",
                _PROVIDER_UNAVAILABLE_MESSAGE,
                502,
                retryable=is_transient,
                report_deadletter=True,
            )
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
        started = monotonic()
        model_calls = tool_calls = output_tokens = 0
        output_allowance = 0
        sessions = InMemorySessionService()
        session = None
        runner = None
        terminal_error: ServiceError | None = None

        def remember(error: ServiceError):
            nonlocal terminal_error
            terminal_error = error

        def budget_exceeded(kind: str):
            error = _budget_error()
            remember(error)
            log_event(
                logger,
                logging.WARNING,
                "chat_budget_exceeded",
                project_id=payload.project_id,
                budget_kind=kind,
                model_calls=model_calls,
                tool_calls=tool_calls,
                output_tokens=output_tokens,
            )
            return error

        async def before_model(callback_context, llm_request):
            nonlocal model_calls, output_allowance
            if model_calls >= settings.max_model_calls:
                raise budget_exceeded("model")
            output_allowance = settings.max_output_tokens - output_tokens
            if output_allowance <= 0:
                raise budget_exceeded("output")
            model_calls += 1
            llm_request.config.max_output_tokens = output_allowance

        async def after_model(callback_context, llm_response):
            nonlocal output_tokens
            usage = llm_response.usage_metadata
            # Thiếu usage phải tính toàn bộ cap, kể cả model trả function call.
            used = usage.candidates_token_count if usage else None
            step_tokens = used if used is not None and used >= 0 else output_allowance
            output_tokens += step_tokens
            log_event(
                logger,
                logging.DEBUG,
                "chat_model_call_finished",
                project_id=payload.project_id,
                model_calls=model_calls,
                step_tokens=step_tokens,
                output_tokens=output_tokens,
            )
            if output_tokens > settings.max_output_tokens:
                raise budget_exceeded("output")

        async def before_tool(tool, args, tool_context):
            nonlocal tool_calls
            if tool_calls >= settings.max_context_tool_calls:
                raise budget_exceeded("tool")
            tool_calls += 1
            raw_name = getattr(tool, "__name__", None) or getattr(tool, "name", None)
            log_event(
                logger,
                logging.DEBUG,
                "chat_tool_call_started",
                project_id=payload.project_id,
                tool_name=raw_name if raw_name in _ALLOWED_CHAT_TOOLS else "unknown",
                tool_calls=tool_calls,
            )

        async def tool_error(tool, args, tool_context, error):
            safe = (
                error
                if isinstance(error, ServiceError)
                else ServiceError(
                    "CONTEXT_UNAVAILABLE", "Chưa lấy được dữ liệu cần thiết để xử lý yêu cầu.", 502
                )
            )
            log_event(
                logger,
                logging.WARNING,
                "chat_tool_error",
                project_id=payload.project_id,
                error_code=safe.code,
                exc_type=type(error).__name__,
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
                    raise ServiceError("PROVIDER_UNAVAILABLE", _PROVIDER_UNAVAILABLE_MESSAGE, 502)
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
                turn_payload = payload.model_dump(mode="json")
                prefetched_project = next(
                    (doc for doc in pool.documents.values() if doc.domain == "project"),
                    None,
                )
                if prefetched_project is not None and isinstance(prefetched_project.data, dict):
                    project_data = prefetched_project.data
                    turn_payload["prefetched_project"] = {
                        key: project_data[key]
                        for key in (
                            "id",
                            "identifier",
                            "name",
                            "start_date",
                            "end_date",
                            "default_state_id",
                            "workflow_states",
                        )
                        if key in project_data
                    }
                prompt = json.dumps(turn_payload, ensure_ascii=False)
                log_event(
                    logger,
                    logging.INFO,
                    "chat_runtime_started",
                    project_id=payload.project_id,
                    model=settings.model,
                    max_model_calls=settings.max_model_calls,
                )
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
                                log_event(
                                    logger,
                                    logging.WARNING,
                                    "chat_provider_error",
                                    project_id=payload.project_id,
                                    attempt=attempt,
                                    reason="adk_event_error_code",
                                )
                                remember(
                                    ServiceError(
                                        "PROVIDER_UNAVAILABLE",
                                        _PROVIDER_UNAVAILABLE_MESSAGE,
                                        502,
                                        report_deadletter=True,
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
                        try:
                            output = validate_chat_output(raw, pool.documents)
                        except ChatEvidenceRequired as error:
                            if (
                                error.reason == "missing_permissions"
                                and not any(
                                    doc.domain == "permissions" for doc in pool.documents.values()
                                )
                                and callable(getattr(pool, "get_action_permissions", None))
                            ):
                                if tool_calls >= settings.max_context_tool_calls:
                                    raise budget_exceeded("tool") from None
                                tool_calls += 1
                                log_event(
                                    logger,
                                    logging.DEBUG,
                                    "chat_tool_call_started",
                                    project_id=payload.project_id,
                                    tool_name="get_action_permissions",
                                    tool_calls=tool_calls,
                                )
                                await pool.get_action_permissions()
                                validate_chat_context(
                                    payload,
                                    pool.documents,
                                    settings.context_max_age_seconds,
                                    datetime.now(UTC),
                                )
                                output = validate_chat_output(raw, pool.documents)
                            else:
                                raise
                        log_event(
                            logger,
                            logging.INFO,
                            "chat_runtime_succeeded",
                            project_id=payload.project_id,
                            attempt=attempt,
                            model_calls=model_calls,
                            tool_calls=tool_calls,
                            output_tokens=output_tokens,
                            result_kind=output.kind,
                            duration_ms=round((monotonic() - started) * 1000, 2),
                        )
                        return output
                    except ChatEvidenceRequired as error:
                        retrying = attempt < settings.max_revisions
                        log_event(
                            logger,
                            logging.WARNING,
                            "chat_output_evidence_required",
                            project_id=payload.project_id,
                            attempt=attempt,
                            retrying=retrying,
                            reason=error.reason,
                            result_kind=error.result_kind,
                            docs_count=len(pool.documents),
                            domains=sorted({doc.domain for doc in pool.documents.values()}),
                        )
                        if not retrying:
                            if error.reason == "unverified_clarification_option":
                                clarification = sanitize_unverified_clarification(
                                    raw, pool.documents
                                )
                                if clarification is not None:
                                    log_event(
                                        logger,
                                        logging.INFO,
                                        "chat_runtime_clarification_fallback",
                                        project_id=payload.project_id,
                                        attempt=attempt,
                                        reason=error.reason,
                                        model_calls=model_calls,
                                        tool_calls=tool_calls,
                                        output_tokens=output_tokens,
                                        duration_ms=round((monotonic() - started) * 1000, 2),
                                    )
                                    return clarification
                            raise ServiceError(
                                "CONTEXT_UNAVAILABLE",
                                "Chưa xác minh đủ dữ liệu để đề xuất thay đổi. "
                                "Vui lòng gửi lại yêu cầu.",
                                502,
                            ) from None
                        prompt = error.revision_instruction or (
                            str(error)
                            + " Hãy dùng công cụ đọc dữ liệu cần thiết. Nếu còn thiếu thông tin "
                            "nghiệp vụ từ người dùng, trả câu hỏi làm rõ, không bịa dữ liệu."
                        )
                    except ChatPlanValidationError as error:
                        retrying = attempt < settings.max_revisions
                        log_event(
                            logger,
                            logging.WARNING,
                            "chat_output_validation_failed",
                            project_id=payload.project_id,
                            attempt=attempt,
                            retrying=retrying,
                            exc_type=type(error).__name__,
                            reason=error.reason,
                            fields=error.fields or None,
                        )
                        if not retrying:
                            clarification = missing_business_clarification(error)
                            if clarification is not None:
                                log_event(
                                    logger,
                                    logging.INFO,
                                    "chat_runtime_clarification_fallback",
                                    project_id=payload.project_id,
                                    attempt=attempt,
                                    reason=error.reason,
                                    model_calls=model_calls,
                                    tool_calls=tool_calls,
                                    output_tokens=output_tokens,
                                    duration_ms=round((monotonic() - started) * 1000, 2),
                                )
                                return clarification
                            raise ServiceError(
                                "PLAN_INVALID", plan_invalid_message(error.reason), 422
                            ) from None
                        prompt = error.revision_instruction
                    except (ValidationError, ValueError) as error:
                        retrying = attempt < settings.max_revisions
                        log_event(
                            logger,
                            logging.WARNING,
                            "chat_output_validation_failed",
                            project_id=payload.project_id,
                            attempt=attempt,
                            retrying=retrying,
                            exc_type=type(error).__name__,
                            fields=(
                                validation_locs(error.errors())
                                if isinstance(error, ValidationError)
                                else None
                            ),
                        )
                        if not retrying:
                            if isinstance(error, ValidationError):
                                clarification = missing_business_clarification(error)
                                if clarification is not None:
                                    log_event(
                                        logger,
                                        logging.INFO,
                                        "chat_runtime_clarification_fallback",
                                        project_id=payload.project_id,
                                        attempt=attempt,
                                        model_calls=model_calls,
                                        tool_calls=tool_calls,
                                        output_tokens=output_tokens,
                                        duration_ms=round((monotonic() - started) * 1000, 2),
                                    )
                                    return clarification
                            raise ServiceError(
                                "OUTPUT_VALIDATION_FAILED",
                                "Chưa tạo được phản hồi hợp lệ. Vui lòng diễn đạt lại yêu cầu.",
                                422,
                            ) from None
                        # Chỉ đưa đường dẫn trường schema an toàn, không đưa raw output hay dữ liệu.
                        prompt = schema_revision_instruction(error)
                raise AssertionError("Unreachable bounded revision loop")
        except TimeoutError:
            log_event(
                logger,
                logging.WARNING,
                "chat_runtime_failed",
                project_id=payload.project_id,
                error_code="WORKFLOW_TIMEOUT",
                model_calls=model_calls,
                tool_calls=tool_calls,
                output_tokens=output_tokens,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise ServiceError(
                "WORKFLOW_TIMEOUT", "Yêu cầu vượt thời gian xử lý. Vui lòng gửi lại yêu cầu.", 504
            ) from None
        except LlmCallsLimitExceededError:
            err = budget_exceeded("model")
            log_event(
                logger,
                logging.WARNING,
                "chat_runtime_failed",
                project_id=payload.project_id,
                error_code=err.code,
                model_calls=model_calls,
                tool_calls=tool_calls,
                output_tokens=output_tokens,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise err from None
        except ServiceError as error:
            if error.code == "PROVIDER_UNAVAILABLE" and error.report_deadletter:
                error.deadletter_attempts = model_calls
            log_event(
                logger,
                logging.ERROR if error.status_code >= 500 else logging.WARNING,
                "chat_runtime_failed",
                project_id=payload.project_id,
                error_code=error.code,
                status_code=error.status_code,
                model_calls=model_calls,
                tool_calls=tool_calls,
                output_tokens=output_tokens,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise
        except Exception as exc:
            log_event(
                logger,
                logging.ERROR,
                "chat_runtime_failed",
                project_id=payload.project_id,
                error_code="PROVIDER_UNAVAILABLE",
                exc_type=type(exc).__name__,
                model_calls=model_calls,
                tool_calls=tool_calls,
                output_tokens=output_tokens,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            # Không trả raw exception/context/credential, không đoán khả năng thử lại.
            raise ServiceError(
                "PROVIDER_UNAVAILABLE",
                _PROVIDER_UNAVAILABLE_MESSAGE,
                502,
                report_deadletter=True,
                deadletter_attempts=model_calls,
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
