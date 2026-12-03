"""Xử lý một job; Celery task chỉ gọi use case này."""

import asyncio
import logging
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from pydantic import ValidationError

from errors import ServiceError, failure
from models import SucceededAiResponse
from models.budget import BudgetKind
from models.logging_context import log_event, traceback_frames, validation_locs
from models.validation import validate_result

from .ports import Authenticator, Authorizer, RequestExecutor, RequestRepository
from .responses import failed_response

logger = logging.getLogger(__name__)


class RequestWorker:
    def __init__(
        self,
        repository: RequestRepository,
        authenticator: Authenticator,
        authorizer: Authorizer,
        executor: RequestExecutor,
    ):
        self.repository = repository
        self.authenticator = authenticator
        self.authorizer = authorizer
        self.executor = executor

    async def execute(self, request_id: UUID) -> bool:
        stored = await asyncio.to_thread(self.repository.claim, request_id, datetime.now(UTC))
        if stored is None:
            log_event(
                logger,
                logging.DEBUG,
                "worker_request_not_claimed",
                request_id=request_id,
            )
            return False
        started = monotonic()
        log_event(
            logger,
            logging.INFO,
            "worker_request_started",
            request_id=request_id,
            intent=stored.payload.intent.value,
            target_type=stored.payload.target.type if stored.payload.target else None,
        )

        async def charge(kind: BudgetKind, limit: int, amount: int = 1) -> int:
            allowed = await asyncio.to_thread(
                self.repository.consume,
                request_id,
                stored.execution_token,
                kind,
                limit,
                datetime.now(UTC),
                amount,
            )
            if allowed is None:
                log_event(
                    logger,
                    logging.WARNING,
                    "worker_budget_exceeded",
                    request_id=request_id,
                    intent=stored.payload.intent.value,
                    budget_kind=kind,
                )
                raise failure("BUDGET_EXCEEDED", 429)
            return allowed

        try:
            remaining = (stored.deadline - datetime.now(UTC)).total_seconds()
            async with asyncio.timeout(max(0, remaining)):
                principal = await self.authenticator.authenticate(stored.credential)
                if principal.user_id != stored.user_id:
                    raise failure("AUTHENTICATION_REQUIRED", 401)
                await self.authorizer.authorize(principal, stored.payload)
                response = await self.executor.execute(stored, principal, charge)
                if (
                    not isinstance(response, SucceededAiResponse)
                    or response.request_id != request_id
                    or response.intent != stored.payload.intent
                    or response.output_schema_version != stored.payload.output_schema_version
                ):
                    log_event(
                        logger,
                        logging.WARNING,
                        "worker_output_envelope_mismatch",
                        request_id=request_id,
                        intent=stored.payload.intent.value,
                        error_code="OUTPUT_VALIDATION_FAILED",
                    )
                    raise failure("OUTPUT_VALIDATION_FAILED", 422)
                try:
                    validate_result(stored.payload.intent, response.result)
                except (ValidationError, ValueError) as exc:
                    log_event(
                        logger,
                        logging.WARNING,
                        "worker_output_validation_failed",
                        request_id=request_id,
                        intent=stored.payload.intent.value,
                        error_code="OUTPUT_VALIDATION_FAILED",
                        exc_type=type(exc).__name__,
                        fields=(
                            validation_locs(exc.errors())
                            if isinstance(exc, ValidationError)
                            else None
                        ),
                    )
                    raise failure("OUTPUT_VALIDATION_FAILED", 422) from None
                log_event(
                    logger,
                    logging.INFO,
                    "worker_request_succeeded",
                    request_id=request_id,
                    intent=stored.payload.intent.value,
                    status=response.status,
                    duration_ms=round((monotonic() - started) * 1000, 2),
                )
        except TimeoutError:
            log_event(
                logger,
                logging.WARNING,
                "worker_request_failed",
                request_id=request_id,
                intent=stored.payload.intent.value,
                error_code="WORKFLOW_TIMEOUT",
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            response = failed_response(
                stored.payload,
                request_id,
                stored.response.created_at,
                datetime.now(UTC),
                failure("WORKFLOW_TIMEOUT", 504),
            )
        except ServiceError as error:
            log_event(
                logger,
                logging.ERROR if error.status_code >= 500 else logging.WARNING,
                "worker_request_failed",
                request_id=request_id,
                intent=stored.payload.intent.value,
                error_code=error.code,
                status_code=error.status_code,
                reason=error.details.get("reason") if isinstance(error.details, dict) else None,
                retryable=error.retryable,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            response = failed_response(
                stored.payload, request_id, stored.response.created_at, datetime.now(UTC), error
            )
        except Exception as exc:
            log_event(
                logger,
                logging.ERROR,
                "worker_request_internal_error",
                request_id=request_id,
                intent=stored.payload.intent.value,
                error_code="INTERNAL_ERROR",
                exc_type=type(exc).__name__,
                frames=traceback_frames(exc),
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            response = failed_response(
                stored.payload,
                request_id,
                stored.response.created_at,
                datetime.now(UTC),
                failure("INTERNAL_ERROR", 500),
            )
        return await asyncio.to_thread(
            self.repository.stage_completion,
            request_id,
            stored.execution_token,
            response,
            datetime.now(UTC),
        )
