"""API chat; trạng thái, hủy và xác minh kế hoạch tách khỏi xác nhận áp dụng."""

import asyncio
import json
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Security
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import APIKeyHeader

from errors import ServiceError, public_error, public_error_payload
from models.chat import ChatTurnInput, PublicChatPlan
from models.chat_transport import (
    ChatErrorResponse,
    ChatPlanRevision,
    ChatTurnResponse,
    VerifyChatPlan,
)
from models.logging_context import log_event
from models.security import Principal

from .dependencies import get_principal, require_work_service_key

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/ai/v1",
    responses={
        code: {"model": ChatErrorResponse, "description": "Không hoàn thành được yêu cầu."}
        for code in (401, 403, 404, 409, 422, 429, 500, 502, 503, 504)
    },
)
work_caller_key = APIKeyHeader(
    name="X-Service-Key",
    scheme_name="WorkCaller",
    auto_error=False,
    description=(
        "Khóa dùng chung AI_WORK_SERVICE_KEY; verify yêu cầu thêm Bearer actor "
        "và không thay xác nhận của người dùng."
    ),
)


def get_chat(request: Request):
    service = request.app.state.chat_application
    if service is None:
        raise ServiceError("CHAT_UNAVAILABLE", "Trợ lý hội thoại hiện chưa sẵn sàng.", 503)
    return service


@router.post(
    "/chat/turns",
    response_model=ChatTurnResponse,
    status_code=202,
    responses={200: {"model": ChatTurnResponse, "description": "Lượt gửi trước đã hoàn tất."}},
)
async def create_chat_turn(
    payload: ChatTurnInput,
    service: Annotated[object, Depends(get_chat)],
    principal: Annotated[Principal, Depends(get_principal)],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=256)],
):
    response = await service.create(payload, principal, idempotency_key)
    return JSONResponse(
        status_code=202 if response.status in {"queued", "running"} else 200,
        content=response.model_dump(mode="json", exclude_none=True),
        headers={
            "Location": f"/api/ai/v1/chat/turns/{response.turn_id}",
            "Cache-Control": "no-store",
        },
    )


@router.get("/chat/turns/{turn_id}", response_model=ChatTurnResponse)
async def get_chat_turn(
    turn_id: UUID,
    service: Annotated[object, Depends(get_chat)],
    principal: Annotated[Principal, Depends(get_principal)],
):
    response = await service.get(turn_id, principal)
    return JSONResponse(
        content=response.model_dump(mode="json", exclude_none=True),
        headers={"Cache-Control": "no-store"},
    )


@router.post("/chat/turns/{turn_id}/cancel", response_model=ChatTurnResponse)
async def cancel_chat_turn(
    turn_id: UUID,
    service: Annotated[object, Depends(get_chat)],
    principal: Annotated[Principal, Depends(get_principal)],
):
    response = await service.cancel(turn_id, principal)
    return JSONResponse(
        content=response.model_dump(mode="json", exclude_none=True),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/chat/turns/{turn_id}/events")
async def stream_chat_turn(
    turn_id: UUID,
    request: Request,
    service: Annotated[object, Depends(get_chat)],
    principal: Annotated[Principal, Depends(get_principal)],
):
    # Kiểm tra trước khi gửi header; JWT chỉ nhận qua Bearer.
    await service.get(turn_id, principal)

    async def events():
        previous = None
        while not await request.is_disconnected():
            try:
                # Kiểm lại phiên Identity và quyền Project ở mỗi lần đọc stream.
                current_principal = await request.app.state.authenticator.authenticate(
                    principal.bearer
                )
                if current_principal.user_id != principal.user_id:
                    raise ServiceError(
                        "AUTHENTICATION_REQUIRED", "Phiên đăng nhập không hợp lệ.", 401
                    )
                response = await service.get(turn_id, current_principal)
            except ServiceError as error:
                error = public_error(error)
                log_event(
                    logger,
                    logging.WARNING,
                    "chat_stream_error",
                    turn_id=turn_id,
                    status_code=error.status_code,
                    error_code=error.code,
                    reason=error.details.get("reason") if isinstance(error.details, dict) else None,
                    retryable=error.retryable,
                )
                yield (
                    "event: error\ndata: "
                    + json.dumps(
                        {
                            **public_error_payload(error, request.state.trace_id),
                            "status_code": error.status_code,
                        },
                        ensure_ascii=False,
                    )
                    + "\n\n"
                )
                return
            data = response.model_dump_json(exclude_none=True)
            if data != previous:
                yield f"event: status\ndata: {data}\n\n"
                previous = data
            if response.status not in {"queued", "running"}:
                return
            yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.get("/chat/plans/{plan_id}", response_model=PublicChatPlan)
async def get_chat_plan(
    plan_id: UUID,
    service: Annotated[object, Depends(get_chat)],
    principal: Annotated[Principal, Depends(get_principal)],
):
    plan = await service.plans.get(plan_id, principal)
    return JSONResponse(
        content=plan.public().model_dump(mode="json", exclude_unset=True),
        headers={"Cache-Control": "no-store"},
    )


@router.post("/chat/plans/{plan_id}/revisions", status_code=201, response_model=PublicChatPlan)
async def revise_chat_plan(
    plan_id: UUID,
    payload: ChatPlanRevision,
    service: Annotated[object, Depends(get_chat)],
    principal: Annotated[Principal, Depends(get_principal)],
):
    parent = await service.plans.get(plan_id, principal)
    log_event(
        logger,
        logging.DEBUG,
        "chat_plan_revise_requested",
        parent_plan_id=plan_id,
        project_id=parent.project_id,
        action_count=len(payload.actions),
    )
    plan = await service.plans.create(payload.actions, principal, parent.project_id, plan_id)
    return JSONResponse(
        status_code=201,
        content=plan.public().model_dump(mode="json", exclude_unset=True),
        headers={"Cache-Control": "no-store"},
    )


@router.post("/internal/chat/plans/{plan_id}/verify", response_model=PublicChatPlan)
async def verify_chat_plan(
    plan_id: UUID,
    payload: VerifyChatPlan,
    request: Request,
    service: Annotated[object, Depends(get_chat)],
    principal: Annotated[Principal, Depends(get_principal)],
    service_key: Annotated[str | None, Security(work_caller_key)] = None,
):
    require_work_service_key(request, service_key)
    plan = await service.plans.verify(plan_id, payload.version, payload.digest, principal)
    return JSONResponse(
        content=plan.public().model_dump(mode="json", exclude_unset=True),
        headers={"Cache-Control": "no-store"},
    )
