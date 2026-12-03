"""HTTP error envelope; không phát tán token/raw validation input."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from errors import ServiceError, failure, public_error
from models.logging_context import log_event, traceback_frames

logger = logging.getLogger(__name__)


def _request_path(request: Request) -> str | None:
    route = request.scope.get("route")
    return getattr(route, "path", request.scope.get("path"))


def error_response(request: Request, error: ServiceError) -> JSONResponse:
    error = public_error(error)
    headers = {}
    if error.status_code == 401 and error.code == "AUTHENTICATION_REQUIRED":
        headers["WWW-Authenticate"] = "Bearer"
    retry_after = error.details.get("retry_after_seconds")
    if (
        error.status_code == 429
        and error.code == "RATE_LIMITED"
        and error.details.get("reason") in {"REQUEST_RATE_LIMIT", "ACTIVE_REQUEST_LIMIT"}
        and type(retry_after) is int
        and retry_after > 0
    ):
        headers["Retry-After"] = str(retry_after)
    return JSONResponse(
        status_code=error.status_code,
        headers=headers,
        content={
            "error": {
                "code": error.code,
                "message": error.message,
                "details": error.details,
                "request_id": error.request_id or getattr(request.state, "trace_id", None),
                "retryable": error.retryable,
            }
        },
    )


async def handle_service_error(request: Request, error: ServiceError) -> JSONResponse:
    public = public_error(error)
    level = logging.ERROR if public.status_code >= 500 else logging.WARNING
    log_event(
        logger,
        level,
        "http_service_error",
        method=request.scope.get("method"),
        path=_request_path(request),
        status_code=public.status_code,
        error_code=public.code,
        reason=public.details.get("reason") if isinstance(public.details, dict) else None,
        retryable=public.retryable,
    )
    return error_response(request, error)


async def handle_validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
    fields = [".".join(str(part) for part in item["loc"]) for item in error.errors()]
    log_event(
        logger,
        logging.WARNING,
        "http_validation_error",
        method=request.scope.get("method"),
        path=_request_path(request),
        status_code=422,
        error_code="INVALID_INPUT",
        fields=fields,
    )
    return error_response(
        request,
        ServiceError(
            "INVALID_INPUT", "Dữ liệu yêu cầu không hợp lệ.", 422, details={"fields": fields}
        ),
    )


async def handle_internal_error(request: Request, error: Exception) -> JSONResponse:
    log_event(
        logger,
        logging.ERROR,
        "http_internal_error",
        method=request.scope.get("method"),
        path=_request_path(request),
        status_code=500,
        error_code="INTERNAL_ERROR",
        exc_type=type(error).__name__,
        frames=traceback_frames(error),
    )
    return error_response(request, failure("INTERNAL_ERROR", 500))


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ServiceError, handle_service_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_internal_error)
