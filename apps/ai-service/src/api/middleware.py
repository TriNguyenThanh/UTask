"""Gắn trace ID cho request/response và log metadata độ trễ HTTP."""

import logging
from collections.abc import Awaitable, Callable
from time import monotonic
from uuid import UUID, uuid4

from fastapi import Request, Response

from errors import failure
from models.logging_context import bind_request_id, log_event, traceback_frames

from .exception_handlers import error_response

logger = logging.getLogger("api.http")


async def request_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    try:
        trace_id = str(UUID(request.headers.get("X-Request-ID", "")))
    except ValueError:
        trace_id = str(uuid4())
    request.state.trace_id = trace_id
    started = monotonic()
    with bind_request_id(trace_id):
        try:
            response = await call_next(request)
        except Exception as exc:
            log_event(
                logger,
                logging.ERROR,
                "http_unhandled_exception",
                method=request.method,
                path=request.url.path,
                status_code=500,
                error_code="INTERNAL_ERROR",
                exc_type=type(exc).__name__,
                frames=traceback_frames(exc),
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
            response = error_response(request, failure("INTERNAL_ERROR", 500))
        else:
            route = request.scope.get("route")
            path = getattr(route, "path", request.url.path)
            level = logging.DEBUG if path == "/healthz" else logging.INFO
            log_event(
                logger,
                level,
                "http_request_completed",
                method=request.method,
                path=path,
                status_code=response.status_code,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )
    response.headers["X-Request-ID"] = trace_id
    return response
