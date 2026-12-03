"""Nhận request; API chỉ chờ persistence, không thực thi workflow."""

import asyncio
import logging
from datetime import UTC, datetime
from uuid import UUID

from errors import ServiceError, failure
from models import AiResponse, CreateAiRequest, FailedAiResponse, QueuedAiResponse
from models.logging_context import log_event

from .ports import Authorizer, Principal, RequestRepository

logger = logging.getLogger(__name__)


class AiApplicationService:
    def __init__(
        self,
        repository: RequestRepository,
        authorizer: Authorizer,
        sync_timeout: float = 10,
        poll_interval: float = 0.1,
    ):
        self.repository = repository
        self.authorizer = authorizer
        self.sync_timeout = sync_timeout
        self.poll_interval = poll_interval

    async def create_request(
        self, payload: CreateAiRequest, *, principal: Principal, idempotency_key: str
    ) -> AiResponse:
        await self.authorizer.authorize(principal, payload)
        stored = await asyncio.to_thread(
            self.repository.enqueue,
            payload,
            principal.user_id,
            idempotency_key,
            principal.bearer,
            datetime.now(UTC),
        )
        log_event(
            logger,
            logging.INFO,
            "request_enqueued",
            request_id=stored.request_id,
            intent=payload.intent.value,
            target_type=payload.target.type if payload.target else None,
            status=stored.response.status,
        )
        end = asyncio.get_running_loop().time() + self.sync_timeout
        while stored.response.status not in {"succeeded", "failed"}:
            remaining = end - asyncio.get_running_loop().time()
            if remaining <= 0:
                # V1 POST 202 dùng queued envelope; GET cung cấp trạng thái running thực tế.
                log_event(
                    logger,
                    logging.INFO,
                    "request_sync_timeout",
                    request_id=stored.request_id,
                    intent=payload.intent.value,
                    status="queued",
                )
                return QueuedAiResponse(
                    request_id=stored.request_id,
                    intent=payload.intent,
                    status="queued",
                    output_schema_version=payload.output_schema_version,
                    created_at=stored.response.created_at,
                    status_url=f"/api/ai/v1/requests/{stored.request_id}",
                )
            await asyncio.sleep(min(self.poll_interval, remaining))
            stored = await self._owned(stored.request_id, principal.user_id)
        if isinstance(stored.response, FailedAiResponse):
            error = stored.response.error
            http = {
                "PROVIDER_UNAVAILABLE": 502,
                "WORKFLOW_TIMEOUT": 504,
                "TARGET_ACCESS_DENIED": 403,
                "AUTHENTICATION_REQUIRED": 401,
                "OUTPUT_VALIDATION_FAILED": 422,
                "RATE_LIMITED": 429,
                "INTERNAL_ERROR": 500,
            }.get(error.code, 502)
            log_event(
                logger,
                logging.ERROR if http >= 500 else logging.WARNING,
                "request_failed",
                request_id=stored.request_id,
                intent=payload.intent.value,
                error_code=error.code,
                status_code=http,
                reason=error.details.get("reason") if isinstance(error.details, dict) else None,
                retryable=error.retryable,
            )
            raise ServiceError(
                error.code,
                error.message,
                http,
                error.retryable,
                error.details,
                str(stored.request_id),
            )
        return stored.response

    async def get_request(self, request_id: UUID, *, principal: Principal) -> AiResponse:
        return (await self._owned(request_id, principal.user_id)).response

    async def accept_completions(self, limit: int = 100) -> int:
        """API tiếp nhận kết quả worker; không thực thi lại workflow."""
        return await asyncio.to_thread(self.repository.accept_completions, limit)

    async def _owned(self, request_id: UUID, user_id: str):
        stored = await asyncio.to_thread(self.repository.get, request_id)
        if stored is None or stored.user_id != user_id:
            raise failure("REQUEST_NOT_FOUND", 404)
        return stored
