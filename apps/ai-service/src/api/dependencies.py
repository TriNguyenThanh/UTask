"""Danh tính actor và khóa caller cho API hội thoại."""

import hmac
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from errors import failure
from models.security import Principal

bearer_scheme = HTTPBearer(auto_error=False)


async def get_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Principal:
    if credentials is None:
        raise failure("AUTHENTICATION_REQUIRED", 401)
    return await request.app.state.authenticator.authenticate(credentials.credentials)


def require_work_service_key(request: Request, supplied: str | None) -> None:
    expected = request.app.state.work_service_key
    if (
        not expected
        or not expected.isascii()
        or not expected.isprintable()
        or expected.strip() != expected
        or not 32 <= len(expected) <= 4096
        or not supplied
        or not hmac.compare_digest(expected.encode(), supplied.encode())
    ):
        raise failure("SERVICE_AUTHENTICATION_FAILED", 403)
