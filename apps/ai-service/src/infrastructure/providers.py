"""ADK runtime/provider adapter; model cấu hình ngoài nghiệp vụ."""

import asyncio
import logging
from datetime import UTC, datetime
from time import monotonic
from urllib.parse import urlsplit
from uuid import UUID

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models import BaseLlm
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from application.ports import StoredRequest
from config import Settings
from context.tools import ContextToolPool
from errors import ServiceError, failure
from models import CreateAiRequest, SucceededAiResponse
from models.logging_context import log_event
from models.security import Principal
from models.validation import validate_result
from workflow.bounded import build_workflow
from workflow.instructions import build_instruction
from workflow.ports import Charge, ContextGateway

logger = logging.getLogger(__name__)


def build_litellm_model(settings: Settings) -> LiteLlm:
    """Tạo model qua custom OpenAI-compatible endpoint; không chọn provider ngầm."""
    if not settings.model:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_MODEL_REQUIRED"}
        raise error
    model_name = settings.model.removeprefix("openai/")
    if not model_name:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "LITELLM_OPENAI_MODEL_REQUIRED"}
        raise error
    if not settings.llm_api_base:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_LLM_API_BASE_REQUIRED"}
        raise error
    try:
        parsed_base = urlsplit(settings.llm_api_base)
        valid_base = (
            not any(character.isspace() for character in settings.llm_api_base)
            and parsed_base.scheme in {"http", "https"}
            and bool(parsed_base.hostname)
            and (parsed_base.port is None or 1 <= parsed_base.port <= 65535)
            and parsed_base.username is None
            and parsed_base.password is None
            and parsed_base.query == ""
            and parsed_base.fragment == ""
        )
    except ValueError:
        valid_base = False
    if not valid_base:
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_LLM_API_BASE_INVALID"}
        raise error
    if not settings.llm_api_key or not settings.llm_api_key.get_secret_value().strip():
        error = failure("PROVIDER_UNAVAILABLE", 502)
        error.details = {"reason": "AI_LLM_API_KEY_REQUIRED"}
        raise error
    return LiteLlm(
        model=f"openai/{model_name}",
        api_base=settings.llm_api_base,
        api_key=settings.llm_api_key.get_secret_value(),
        num_retries=0,
        max_retries=0,
        response_format={"type": "json_object"},
    )


class AdkRuntime:
    def __init__(self, settings: Settings, model: BaseLlm | None = None):
        self.settings = settings
        self.model = model

    async def run(
        self,
        request_id: UUID,
        payload: CreateAiRequest,
        created_at: datetime,
        pool: ContextToolPool,
        charge: Charge,
        deadline: datetime,
    ) -> SucceededAiResponse:
        settings = self.settings
        started = monotonic()
        remaining = (deadline - datetime.now(UTC)).total_seconds()
        if remaining <= 0:
            raise failure("WORKFLOW_TIMEOUT", 504)
        log_event(
            logger,
            logging.INFO,
            "workflow_started",
            request_id=request_id,
            intent=payload.intent.value,
            target_type=payload.target.type if payload.target else None,
            model=settings.model,
        )

        output_allowance = settings.max_output_tokens

        async def before_model(callback_context, llm_request):
            nonlocal output_allowance
            output_allowance = await charge("output", settings.max_output_tokens, 0)
            if output_allowance <= 0:
                raise failure("BUDGET_EXCEEDED", 429)
            llm_request.config.max_output_tokens = output_allowance
            await charge("model", settings.max_model_calls)

        async def after_model(callback_context, llm_response):
            usage = llm_response.usage_metadata
            # Khi SDK thiếu usage, trừ toàn bộ cap; không cho budget trở thành vô hạn.
            tokens = (
                # LiteLlm maps completion_tokens (including reasoning) to candidates.
                usage.candidates_token_count
                if usage and usage.candidates_token_count is not None
                else output_allowance
            )
            await charge("output", settings.max_output_tokens, tokens)

        agent = LlmAgent(
            name="domain_agent",
            model=self.model or build_litellm_model(settings),
            instruction=build_instruction(payload),
            tools=pool.tools(),
            generate_content_config=types.GenerateContentConfig(
                max_output_tokens=settings.max_output_tokens,
                temperature=0.2,
                http_options=types.HttpOptions(
                    timeout=int(remaining * 1000), retry_options=types.HttpRetryOptions(attempts=0)
                ),
            ),
            before_model_callback=before_model,
            after_model_callback=after_model,
        )
        # Schema validation do workflow sở hữu để có thể revise và phối hợp domain tools.
        workflow = build_workflow(
            payload.intent,
            agent,
            settings.max_revisions,
            pool.validate_context,
            pool.finalize_result,
        )
        sessions = InMemorySessionService()
        session = await sessions.create_session(
            app_name="utask_ai", user_id="requester", session_id=str(request_id)
        )
        runner = Runner(app_name="utask_ai", agent=workflow, session_service=sessions)
        prompt = payload.model_dump_json(by_alias=True)
        try:
            async with asyncio.timeout(remaining):
                async for _event in runner.run_async(
                    user_id=session.user_id,
                    session_id=session.id,
                    new_message=types.Content(role="user", parts=[types.Part(text=prompt)]),
                    run_config=RunConfig(max_llm_calls=settings.max_model_calls),
                ):
                    pass
                saved = await sessions.get_session(
                    app_name="utask_ai", user_id=session.user_id, session_id=session.id
                )
                result = validate_result(payload.intent, saved.state.get("validated_proposal"))
                log_event(
                    logger,
                    logging.INFO,
                    "workflow_succeeded",
                    request_id=request_id,
                    intent=payload.intent.value,
                    duration_ms=round((monotonic() - started) * 1000, 2),
                )
                return SucceededAiResponse(
                    request_id=request_id,
                    intent=payload.intent,
                    status="succeeded",
                    output_schema_version=payload.output_schema_version,
                    created_at=created_at,
                    updated_at=datetime.now(UTC),
                    completed_at=datetime.now(UTC),
                    result=result,
                    context=pool.metadata(),
                )
        except TimeoutError as error:
            log_event(
                logger,
                logging.WARNING,
                "workflow_failed",
                request_id=request_id,
                intent=payload.intent.value,
                error_code="WORKFLOW_TIMEOUT",
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise failure("WORKFLOW_TIMEOUT", 504) from error
        except ServiceError as error:
            log_event(
                logger,
                logging.ERROR if error.status_code >= 500 else logging.WARNING,
                "workflow_failed",
                request_id=request_id,
                intent=payload.intent.value,
                error_code=error.code,
                status_code=error.status_code,
                reason=error.details.get("reason") if isinstance(error.details, dict) else None,
                retryable=error.retryable,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise
        except Exception as error:
            log_event(
                logger,
                logging.ERROR,
                "workflow_failed",
                request_id=request_id,
                intent=payload.intent.value,
                error_code="PROVIDER_UNAVAILABLE",
                exc_type=type(error).__name__,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise failure("PROVIDER_UNAVAILABLE", 502, retryable=True) from error
        finally:
            await runner.close()


class AdkRequestExecutor:
    def __init__(self, runtime: AdkRuntime, gateway: ContextGateway):
        self.runtime = runtime
        self.gateway = gateway

    async def execute(
        self, stored: StoredRequest, principal: Principal, charge: Charge
    ) -> SucceededAiResponse:
        pool = ContextToolPool(
            self.gateway,
            principal,
            stored.payload,
            charge,
            self.runtime.settings.max_context_tool_calls,
            github_enabled=self.runtime.settings.github_context_enabled,
        )
        return await self.runtime.run(
            stored.request_id,
            stored.payload,
            stored.response.created_at,
            pool,
            charge,
            stored.deadline,
        )
