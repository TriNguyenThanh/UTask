"""Transport REST có giới hạn; domain tool không tự chọn HTTP hoặc credential."""

import asyncio
import json
from typing import get_args, get_origin

import httpx
from pydantic import BaseModel, SecretStr

from config import Settings
from errors import CONTEXT_REJECTION_NOTE, ServiceError, failure
from models.security import Principal

from .observability import configure_context_logging


def _select_fields(value: object, annotation: object) -> object:
    """Loại dữ liệu ngoài allowlist trước validation, không ép kiểu giá trị nguồn."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if not isinstance(value, dict):
            return value
        return {
            key: _select_fields(item, annotation.model_fields[key].annotation)
            for key, item in value.items()
            if key in annotation.model_fields
        }
    if get_origin(annotation) is list and isinstance(value, list):
        item_type = get_args(annotation)[0]
        return [_select_fields(item, item_type) for item in value]
    return value


class InternalContextAdapter:
    def __init__(self, settings: Settings, client: httpx.AsyncClient):
        self.settings = settings
        self.client = client
        configure_context_logging()

    async def _request(
        self,
        method: str,
        url: str,
        principal: Principal,
        service_key: SecretStr | None,
        *,
        body: dict | None = None,
    ) -> tuple[dict, int]:
        if service_key is None or not service_key.get_secret_value().strip():
            raise failure("CONTEXT_UNAVAILABLE")
        headers = {
            "Authorization": f"Bearer {principal.bearer}",
            "X-Service-Key": service_key.get_secret_value(),
        }
        try:
            async with self.client.stream(
                method,
                url,
                headers=headers,
                json=body,
                timeout=self.settings.http_timeout_seconds,
                follow_redirects=False,
            ) as response:
                if response.status_code in {401, 403, 404}:
                    raise failure("TARGET_ACCESS_DENIED", 403)
                if response.status_code == 422:
                    error_bytes = bytearray()
                    try:
                        async for chunk in response.aiter_bytes():
                            if len(error_bytes) + len(chunk) > min(
                                self.settings.max_context_bytes, 16_384
                            ):
                                raise failure("CONTEXT_UNAVAILABLE", retryable=False)
                            error_bytes.extend(chunk)
                        error_payload = json.loads(error_bytes)
                    except asyncio.CancelledError as error:
                        # Keep the exact cancellation for user cancellation and asyncio.timeout.
                        # The pool can still recognize a terminal 422 when its deadline expires.
                        error.add_note(CONTEXT_REJECTION_NOTE)
                        raise
                    except (httpx.HTTPError, ValueError, UnicodeError, RecursionError):
                        raise failure("CONTEXT_UNAVAILABLE", retryable=False) from None
                    error = error_payload.get("error") if isinstance(error_payload, dict) else None
                    if isinstance(error, dict) and error.get("code") == "CONTEXT_TOO_LARGE":
                        raise ServiceError(
                            "CONTEXT_TOO_LARGE",
                            "Dữ liệu đọc quá lớn cho một lượt. "
                            "Vui lòng thu gọn phạm vi hoặc giảm số mục mỗi trang.",
                            422,
                            retryable=False,
                        )
                    raise failure("CONTEXT_UNAVAILABLE", retryable=False)
                if response.status_code != 200:
                    raise failure(
                        "CONTEXT_UNAVAILABLE",
                        retryable=response.status_code == 429 or response.status_code >= 500,
                    )
                body_bytes = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body_bytes) + len(chunk) > self.settings.max_context_bytes:
                        raise failure("CONTEXT_INVALID")
                    body_bytes.extend(chunk)
                payload = json.loads(body_bytes)
                if not isinstance(payload, dict):
                    raise failure("CONTEXT_INVALID")
                return payload, len(body_bytes)
        except httpx.HTTPError as error:
            raise failure("CONTEXT_UNAVAILABLE", retryable=True) from error
        except (ValueError, UnicodeError, RecursionError) as error:
            raise failure("CONTEXT_INVALID") from error
