"""Lượt chat tạm trong bộ nhớ; không gửi transcript tới repository hoặc Celery."""

import asyncio
import hashlib
import hmac
import logging
import secrets
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import UUID, uuid4

from errors import ServiceError, public_error, public_error_payload
from models.chat import ChatTurnInput
from models.chat_transport import ChatPlanResult, ChatReadSource, ChatTurnResponse
from models.logging_context import log_event, request_id_context, traceback_frames
from models.security import Principal

from .chat_ports import ChatExecutor, DeadLetterRecorder

logger = logging.getLogger(__name__)


@dataclass
class TransientTurn:
    owner_id: str
    key: str
    fingerprint: str
    response: ChatTurnResponse


class ChatApplicationService:
    def __init__(
        self,
        executor: ChatExecutor,
        gateway,
        plans,
        *,
        input_ttl_seconds: int = 300,
        retention_seconds: int = 900,
        max_history_messages: int = 20,
        max_history_characters: int = 24000,
        requests_per_minute: int = 5,
        max_active_per_user: int = 2,
        deadletters: DeadLetterRecorder | None = None,
    ):
        self.executor, self.gateway, self.plans = executor, gateway, plans
        self.deadletters = deadletters
        self.input_ttl = input_ttl_seconds
        self.retention = retention_seconds
        self.max_history_messages = max_history_messages
        self.max_history_characters = max_history_characters
        self.requests_per_minute, self.max_active = requests_per_minute, max_active_per_user
        self.turns: dict[UUID, TransientTurn] = {}
        self.tasks: dict[UUID, asyncio.Task] = {}
        self.recent: dict[str, deque] = {}
        self.lock = asyncio.Lock()
        self.fingerprint_key = secrets.token_bytes(32)
        self.closed = False

    def _replay(self, owner_id: str, key: str, fingerprint: str) -> ChatTurnResponse | None:
        for turn in self.turns.values():
            if turn.owner_id == owner_id and turn.key == key:
                if not hmac.compare_digest(turn.fingerprint, fingerprint):
                    raise ServiceError(
                        "IDEMPOTENCY_CONFLICT",
                        "Mã gửi yêu cầu đã được dùng cho nội dung khác. Vui lòng gửi mã mới.",
                        409,
                    )
                return turn.response.model_copy(deep=True)
        return None

    async def create(self, payload: ChatTurnInput, principal: Principal, key: str):
        if (
            len(payload.history) > self.max_history_messages
            or sum(len(item.content) for item in payload.history) > self.max_history_characters
        ):
            raise ServiceError(
                "INVALID_INPUT",
                "Hội thoại gửi kèm vượt giới hạn. "
                "Vui lòng bắt đầu phiên mới hoặc rút gọn nội dung.",
                422,
            )
        await self.gateway.authorize(principal, payload.project_id)
        fingerprint = hmac.new(
            self.fingerprint_key, payload.model_dump_json().encode(), hashlib.sha256
        ).hexdigest()
        async with self.lock:
            if self.closed:
                raise ServiceError("CHAT_UNAVAILABLE", "Trợ lý hội thoại hiện chưa sẵn sàng.", 503)
            self.prune()
            replay = self._replay(principal.user_id, key, fingerprint)
            if replay is not None:
                return replay
            active = [
                turn
                for turn in self.turns.values()
                if turn.owner_id == principal.user_id
                and turn.response.status in {"queued", "running"}
            ]
            session = [
                turn
                for turn in self.turns.values()
                if turn.owner_id == principal.user_id
                and turn.response.session_id == payload.session_id
            ]
            if any(turn.response.project_id != payload.project_id for turn in session):
                raise ServiceError(
                    "CHAT_SESSION_CONFLICT", "Phiên hội thoại đang thuộc một dự án khác.", 409
                )
            if any(turn.response.session_id == payload.session_id for turn in active):
                raise ServiceError(
                    "CHAT_TURN_ACTIVE", "Lượt trước đang xử lý. Vui lòng chờ hoặc hủy lượt đó.", 409
                )
            now = datetime.now(UTC)
            recent = self.recent.setdefault(principal.user_id, deque())
            while recent and recent[0] <= now - timedelta(seconds=60):
                recent.popleft()
            if len(recent) >= self.requests_per_minute:
                raise ServiceError(
                    "RATE_LIMITED",
                    "Bạn đang gửi yêu cầu quá nhanh. Vui lòng chờ một chút rồi thử lại.",
                    429,
                    retryable=True,
                    details={"reason": "REQUEST_RATE_LIMIT", "retry_after_seconds": 60},
                )
            if len(active) >= self.max_active:
                raise ServiceError(
                    "RATE_LIMITED",
                    "Bạn đang có quá nhiều yêu cầu AI đang xử lý. "
                    "Vui lòng chờ một lượt hoàn tất hoặc hủy lượt đó.",
                    429,
                    retryable=True,
                    details={"reason": "ACTIVE_REQUEST_LIMIT"},
                )
            response = ChatTurnResponse(
                turn_id=uuid4(),
                project_id=payload.project_id,
                session_id=payload.session_id,
                status="queued",
                created_at=now,
                updated_at=now,
                expires_at=now + timedelta(seconds=self.retention),
            )
            self.turns[response.turn_id] = TransientTurn(
                principal.user_id, key, fingerprint, response
            )
            recent.append(now)
            task = asyncio.create_task(self._execute(response.turn_id, payload, principal))
            self.tasks[response.turn_id] = task
            task.add_done_callback(lambda _task: self.tasks.pop(response.turn_id, None))
            log_event(
                logger,
                logging.INFO,
                "chat_turn_queued",
                turn_id=response.turn_id,
                session_id=payload.session_id,
                project_id=payload.project_id,
                history_count=len(payload.history),
                has_initial_target=payload.initial_target is not None,
            )
            return response.model_copy(deep=True)

    async def _execute(self, turn_id: UUID, payload: ChatTurnInput, principal: Principal):
        turn = self.turns[turn_id]
        turn.response.status = "running"
        turn.response.updated_at = datetime.now(UTC)
        started = monotonic()
        log_event(
            logger,
            logging.DEBUG,
            "chat_turn_started",
            turn_id=turn_id,
            session_id=payload.session_id,
            project_id=payload.project_id,
        )
        try:
            async with asyncio.timeout(self.input_ttl):
                await self.gateway.authorize(principal, payload.project_id)
                execution = await self.executor.execute(payload, principal)
                output = execution.output
                plan = None
                if output.kind == "plan":
                    plan = await self.plans.create(output.actions, principal, payload.project_id)
                    result = ChatPlanResult(kind="plan", message=output.message, plan=plan.public())
                else:
                    result = output
                turn.response.sources = [
                    ChatReadSource.model_validate(s) for s in execution.sources
                ]
                turn.response.result = result
                turn.response.status = "succeeded"
                log_event(
                    logger,
                    logging.INFO,
                    "chat_turn_succeeded",
                    turn_id=turn_id,
                    session_id=payload.session_id,
                    project_id=payload.project_id,
                    result_kind=result.kind,
                    plan_id=plan.plan_id if plan else None,
                    action_count=len(plan.actions) if plan else 0,
                    source_count=len(turn.response.sources),
                    duration_ms=round((monotonic() - started) * 1000, 2),
                )
        except asyncio.CancelledError:
            turn.response.status = "cancelled"
            turn.response.result = None
            log_event(
                logger,
                logging.INFO,
                "chat_turn_cancelled",
                turn_id=turn_id,
                session_id=payload.session_id,
                project_id=payload.project_id,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            raise
        except TimeoutError:
            turn.response.status = "expired"
            turn.response.error = {
                "code": "CHAT_INPUT_EXPIRED",
                "message": "Lượt xử lý đã hết thời gian. Vui lòng gửi lại yêu cầu.",
                "retryable": False,
                "status_code": 410,
                "details": {},
                "request_id": request_id_context.get(),
            }
            log_event(
                logger,
                logging.WARNING,
                "chat_turn_expired",
                turn_id=turn_id,
                session_id=payload.session_id,
                project_id=payload.project_id,
                error_code="CHAT_INPUT_EXPIRED",
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
        except ServiceError as error:
            if (
                error.code == "PROVIDER_UNAVAILABLE"
                and error.report_deadletter
                and self.deadletters is not None
            ):
                await self._record_provider_deadletter(turn_id, error.deadletter_attempts)
            error = public_error(error)
            turn.response.status = "failed"
            turn.response.error = {
                **public_error_payload(error, request_id_context.get()),
                "status_code": error.status_code,
            }
            log_event(
                logger,
                logging.ERROR if error.status_code >= 500 else logging.WARNING,
                "chat_turn_failed",
                turn_id=turn_id,
                session_id=payload.session_id,
                project_id=payload.project_id,
                status_code=error.status_code,
                error_code=error.code,
                reason=error.details.get("reason") if isinstance(error.details, dict) else None,
                retryable=error.retryable,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
        except Exception as exc:
            turn.response.status = "failed"
            turn.response.error = {
                "code": "INTERNAL_ERROR",
                "message": "Chưa hoàn thành được yêu cầu. Vui lòng gửi lại yêu cầu.",
                "retryable": False,
                "status_code": 500,
                "details": {},
                "request_id": request_id_context.get(),
            }
            log_event(
                logger,
                logging.ERROR,
                "chat_turn_internal_error",
                turn_id=turn_id,
                session_id=payload.session_id,
                project_id=payload.project_id,
                status_code=500,
                error_code="INTERNAL_ERROR",
                exc_type=type(exc).__name__,
                frames=traceback_frames(exc),
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
        finally:
            turn.response.updated_at = datetime.now(UTC)

    async def _record_provider_deadletter(self, turn_id: UUID, attempts: int) -> None:
        assert self.deadletters is not None
        identifier = f"chat-turn:{turn_id}"
        try:
            await self.deadletters.record_provider_failure(
                failure_id=identifier,
                error_code="PROVIDER_UNAVAILABLE",
                reference=identifier,
                attempts=max(0, attempts),
            )
        except Exception as exc:
            log_event(
                logger,
                logging.WARNING,
                "chat_deadletter_record_failed",
                turn_id=turn_id,
                error_code="PROVIDER_UNAVAILABLE",
                exc_type=type(exc).__name__,
            )

    async def get(self, turn_id: UUID, principal: Principal) -> ChatTurnResponse:
        self.prune()
        turn = self.turns.get(turn_id)
        if turn is None or turn.owner_id != principal.user_id:
            raise ServiceError(
                "CHAT_TURN_NOT_FOUND",
                "Không tìm thấy lượt xử lý của bạn. "
                "Nếu phiên đã kết thúc, vui lòng gửi lại yêu cầu.",
                404,
            )
        await self.gateway.authorize(principal, turn.response.project_id)
        return turn.response.model_copy(deep=True)

    async def cancel(self, turn_id: UUID, principal: Principal) -> ChatTurnResponse:
        self.prune()
        turn = self.turns.get(turn_id)
        if turn is None or turn.owner_id != principal.user_id:
            raise ServiceError("CHAT_TURN_NOT_FOUND", "Không tìm thấy lượt xử lý của bạn.", 404)
        task = self.tasks.get(turn_id)
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            turn = self.turns[turn_id]
            turn.response.status = "cancelled"
            turn.response.result = None
            turn.response.sources = []
            turn.response.updated_at = datetime.now(UTC)
            # Chủ lượt được hủy dữ liệu đang xử lý ngay cả khi vừa mất quyền Project.
            # Không trả nội dung hay nguồn dữ liệu đã đọc sau khi quyền thay đổi.
            return turn.response.model_copy(deep=True)
        return await self.get(turn_id, principal)

    def prune(self):
        now = datetime.now(UTC)
        for turn_id, turn in list(self.turns.items()):
            if turn.response.expires_at <= now and turn_id not in self.tasks:
                del self.turns[turn_id]
        for owner_id, recent in list(self.recent.items()):
            while recent and recent[0] <= now - timedelta(seconds=60):
                recent.popleft()
            if not recent:
                del self.recent[owner_id]

    async def close(self):
        async with self.lock:
            self.closed = True
            tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.tasks.clear()
        self.turns.clear()
        self.recent.clear()
