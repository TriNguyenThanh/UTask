"""Mã lỗi công khai phải giữ đúng nguyên nhân qua HTTP, GET và SSE."""

import json
import logging
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from fixtures.chat import (
    ChatAuthenticator,
    ChatExecutorDouble,
    chat_payload,
    chat_service,
    finish_chat,
)
from httpx import ASGITransport, AsyncClient

from config import Settings
from errors import failure
from main import create_app

HEADERS = {"Authorization": "Bearer chat-user", "Idempotency-Key": "one"}
BUDGET_MESSAGE = (
    "Yêu cầu này vượt giới hạn xử lý của một lượt. "
    "Vui lòng thu gọn phạm vi hoặc chia thành các yêu cầu nhỏ hơn."
)


def error_app(service):
    return create_app(
        Settings(_env_file=None),
        authenticator=ChatAuthenticator(),
        chat_application=service,
    )


@pytest.mark.parametrize(
    "code,source_status,public_status",
    [
        ("BUDGET_EXCEEDED", 429, 422),
        ("BUDGET_EXCEEDED", 503, 422),
        ("CONTEXT_STALE", 503, 409),
        ("CONTEXT_UNAVAILABLE", 503, 503),
        ("CONTEXT_INVALID", 503, 502),
        ("AUTH_UNAVAILABLE", 503, 503),
        ("PROVIDER_UNAVAILABLE", 502, 502),
    ],
)
async def test_http_error_preserves_cause_and_uses_matching_status(
    code, source_status, public_status
):
    service = chat_service()
    service.gateway.authorize = AsyncMock(side_effect=failure(code, source_status))
    async with AsyncClient(
        transport=ASGITransport(app=error_app(service)), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json=chat_payload().model_dump(mode="json")
        )
    assert response.status_code == public_status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["retryable"] is False
    assert "Retry-After" not in response.headers
    assert "WWW-Authenticate" not in response.headers
    if code != "PROVIDER_UNAVAILABLE":
        assert error["details"]["reason"] == code
    if code == "BUDGET_EXCEEDED":
        assert error["message"] == BUDGET_MESSAGE
    assert not service.turns
    await service.close()


@pytest.mark.parametrize(
    "code",
    [
        "BUDGET_EXCEEDED",
        "CONTEXT_STALE",
        "CONTEXT_UNAVAILABLE",
        "CONTEXT_INVALID",
        "AUTH_UNAVAILABLE",
    ],
)
async def test_failed_turn_get_sse_and_logs_preserve_the_same_error_cause(code, caplog):
    service = chat_service(ChatExecutorDouble(error=failure(code)))
    caplog.set_level(logging.INFO, logger="application.chat")
    async with AsyncClient(
        transport=ASGITransport(app=error_app(service)), base_url="http://test"
    ) as client:
        accepted = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json=chat_payload().model_dump(mode="json")
        )
        assert accepted.status_code == 202
        await finish_chat(service, UUID(accepted.json()["turn_id"]))
        response = await client.get(accepted.headers["Location"], headers=HEADERS)
        assert response.status_code == 200
        turn = response.json()
        assert turn["status"] == "failed"
        assert turn["error"]["code"] == code
        assert turn["error"]["retryable"] is False
        if code == "BUDGET_EXCEEDED":
            assert turn["error"]["message"] == BUDGET_MESSAGE
        stream = await client.get(accepted.headers["Location"] + "/events", headers=HEADERS)
        assert stream.status_code == 200
        assert "event: status" in stream.text
        streamed = [
            json.loads(line.removeprefix("data: "))
            for line in stream.text.splitlines()
            if line.startswith("data: ")
        ]
        assert streamed[-1]["error"] == turn["error"]
    logged = [
        r.ai_fields for r in caplog.records if getattr(r, "ai_event", None) == "chat_turn_failed"
    ]
    assert len(logged) == 1
    assert logged[0]["error_code"] == logged[0]["reason"] == code
    assert (
        logged[0]["status_code"]
        == {
            "BUDGET_EXCEEDED": 422,
            "CONTEXT_STALE": 409,
            "CONTEXT_UNAVAILABLE": 503,
            "CONTEXT_INVALID": 502,
            "AUTH_UNAVAILABLE": 503,
        }[code]
    )
    await service.close()


@pytest.mark.parametrize("limit", ["frequency", "active"])
async def test_admission_limits_keep_429_with_specific_reason_and_next_step(limit):
    executor = ChatExecutorDouble(wait=limit == "active")
    service = chat_service(
        executor,
        requests_per_minute=1 if limit == "frequency" else 5,
        max_active_per_user=1,
    )
    async with AsyncClient(
        transport=ASGITransport(app=error_app(service)), base_url="http://test"
    ) as client:
        accepted = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json=chat_payload().model_dump(mode="json")
        )
        assert accepted.status_code == 202
        if limit == "frequency":
            await finish_chat(service, UUID(accepted.json()["turn_id"]))
        response = await client.post(
            "/api/ai/v1/chat/turns",
            headers={**HEADERS, "Idempotency-Key": "two"},
            json=chat_payload().model_dump(mode="json"),
        )
        assert response.status_code == 429
        error = response.json()["error"]
        assert error["code"] == "RATE_LIMITED"
        assert error["retryable"] is True
        if limit == "frequency":
            assert error["details"]["reason"] == "REQUEST_RATE_LIMIT"
            assert response.headers["Retry-After"] == "60"
            assert "gửi yêu cầu quá nhanh" in error["message"]
        else:
            assert error["details"]["reason"] == "ACTIVE_REQUEST_LIMIT"
            assert "Retry-After" not in response.headers
            assert "đang xử lý" in error["message"]
            assert "hủy" in error["message"]
    executor.release.set()
    await service.close()


async def test_failed_turn_keeps_status_details_and_original_request_id():
    error = failure("CONTEXT_UNAVAILABLE", retryable=True)
    error.details = {"reason": "CONTEXT_UNAVAILABLE", "retry_after_seconds": 7}
    service = chat_service(ChatExecutorDouble(error=error))
    request_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    async with AsyncClient(
        transport=ASGITransport(app=error_app(service)), base_url="http://test"
    ) as client:
        accepted = await client.post(
            "/api/ai/v1/chat/turns",
            headers={**HEADERS, "X-Request-ID": request_id},
            json=chat_payload().model_dump(mode="json"),
        )
        await finish_chat(service, UUID(accepted.json()["turn_id"]))
        response = await client.get(accepted.headers["Location"], headers=HEADERS)
    assert response.json()["error"] == {
        "code": "CONTEXT_UNAVAILABLE",
        "message": error.message,
        "status_code": 503,
        "details": error.details,
        "retryable": True,
        "request_id": request_id,
    }
    await service.close()


async def test_stream_error_keeps_metadata_after_headers_were_sent():
    service = chat_service()
    async with AsyncClient(
        transport=ASGITransport(app=error_app(service)), base_url="http://test"
    ) as client:
        accepted = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json=chat_payload().model_dump(mode="json")
        )
        turn_id = UUID(accepted.json()["turn_id"])
        await finish_chat(service, turn_id)
        turn = service.turns[turn_id].response
        service.get = AsyncMock(side_effect=[turn, failure("AUTH_UNAVAILABLE", retryable=True)])
        response = await client.get(accepted.headers["Location"] + "/events", headers=HEADERS)
    data = json.loads(
        next(line[6:] for line in response.text.splitlines() if line.startswith("data: "))
    )
    assert data == {
        "code": "AUTH_UNAVAILABLE",
        "message": failure("AUTH_UNAVAILABLE").message,
        "status_code": 503,
        "details": {"reason": "AUTH_UNAVAILABLE"},
        "retryable": True,
        "request_id": response.headers["X-Request-ID"],
    }
    await service.close()


@pytest.mark.parametrize("key", [None, "incorrect"])
async def test_internal_key_rejection_does_not_blame_actor(key):
    service = chat_service()
    app = error_app(service)
    app.state.work_service_key = "valid-internal-service-key" * 2
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/ai/v1/internal/chat/plans/aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa/verify",
            headers={**HEADERS, **({"X-Service-Key": key} if key else {})},
            json={"version": 1, "digest": "a" * 64},
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "SERVICE_AUTHENTICATION_FAILED"
    assert response.json()["error"]["retryable"] is False
    await service.close()
