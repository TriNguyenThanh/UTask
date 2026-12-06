"""API chat, làm rõ, kế hoạch và xác minh chỉ từ caller nội bộ."""

from uuid import UUID, uuid4

import pytest
from fixtures.chat import (
    ChatAuthenticator,
    ChatExecutorDouble,
    chat_payload,
    chat_service,
    create_task_action,
    finish_chat,
)
from httpx import ASGITransport, AsyncClient

from config import Settings
from main import create_app
from models.chat import (
    ChatAnswer,
    ChatClarification,
    ChatPlanOutput,
    ClarificationQuestion,
    DashboardKpiItem,
    KpiGridVisualization,
)

HEADERS = {"Authorization": "Bearer chat-user", "Idempotency-Key": "one"}
WORK_SERVICE_KEY = "shared-ai-work-test-key-32-characters"


def chat_app(service=None):
    return create_app(
        Settings(_env_file=None, work_service_key=WORK_SERVICE_KEY),
        authenticator=ChatAuthenticator(),
        chat_application=service,
    )


async def test_chat_http_auth_validation_error_and_temporary_result():
    service = chat_service()
    app = chat_app(service)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        payload = chat_payload().model_dump(mode="json")
        no_auth = await client.post("/api/ai/v1/chat/turns", json=payload)
        assert no_auth.status_code == 401
        invalid = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json={**payload, "message": " "}
        )
        assert invalid.status_code == 422
        assert invalid.json()["error"]["message"] == "Dữ liệu yêu cầu không hợp lệ."
        assert "input" not in invalid.json()["error"]["details"]
        created = await client.post("/api/ai/v1/chat/turns", headers=HEADERS, json=payload)
        assert created.status_code == 202
        assert created.headers["Cache-Control"] == "no-store"
        await finish_chat(service, UUID(created.json()["turn_id"]))
        result = await client.get(created.headers["Location"], headers=HEADERS)
        assert result.json()["result"]["kind"] == "answer"
        other = await client.get(
            created.headers["Location"], headers={"Authorization": "Bearer chat-other"}
        )
        assert other.status_code == 404
        stream = await client.get(created.headers["Location"] + "/events", headers=HEADERS)
        assert stream.headers["X-Accel-Buffering"] == "no"
        assert "event: status" in stream.text
        assert "answer" in stream.text
        assert "chat-user" not in stream.text
    await service.close()


async def test_clarification_does_not_create_plan():
    clarification = ChatClarification(
        kind="clarification",
        message="Bạn muốn sửa công việc nào?",
        questions=[ClarificationQuestion(question="Vui lòng chọn công việc cần sửa.")],
    )
    service = chat_service(ChatExecutorDouble(clarification))
    async with AsyncClient(
        transport=ASGITransport(app=chat_app(service)), base_url="http://test"
    ) as client:
        created = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json=chat_payload().model_dump(mode="json")
        )
        await finish_chat(service, next(iter(service.turns)))
        result = await client.get(created.headers["Location"], headers=HEADERS)
        assert result.json()["result"]["kind"] == "clarification"
        assert not service.plans.repository._plans
    await service.close()


async def test_chat_http_context_too_large_returns_safe_non_retryable_422():
    import httpx

    from infrastructure.chat_context_http import HttpChatContextAdapter

    service = chat_service()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                422,
                json={
                    "error": {
                        "code": "CONTEXT_TOO_LARGE",
                        "message": "private upstream diagnostics",
                    }
                },
            )
        )
    ) as upstream:
        service.gateway = HttpChatContextAdapter(
            Settings(_env_file=None, environment="test", work_service_key=WORK_SERVICE_KEY),
            upstream,
        )
        async with AsyncClient(
            transport=ASGITransport(app=chat_app(service)), base_url="http://test"
        ) as client:
            response = await client.post(
                "/api/ai/v1/chat/turns",
                headers=HEADERS,
                json=chat_payload().model_dump(mode="json"),
            )
    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "CONTEXT_TOO_LARGE",
        "message": (
            "Dữ liệu đọc quá lớn cho một lượt. Vui lòng thu gọn phạm vi hoặc giảm số mục mỗi trang."
        ),
        "details": {},
        "request_id": response.json()["error"]["request_id"],
        "retryable": False,
    }
    assert not service.turns
    await service.close()


async def test_plan_revision_and_internal_verification_never_apply_business_changes():
    output = ChatPlanOutput(
        kind="plan", message="Đề xuất tạo công việc.", actions=[create_task_action()]
    )
    service = chat_service(ChatExecutorDouble(output))
    app = chat_app(service)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json=chat_payload().model_dump(mode="json")
        )
        await finish_chat(service, next(iter(service.turns)))
        response = await client.get(created.headers["Location"], headers=HEADERS)
        plan = response.json()["result"]["plan"]
        assert "owner" not in plan
        assert "approved" not in plan
        path = "/api/ai/v1/chat/plans/" + plan["plan_id"]
        assert (await client.get(path, headers=HEADERS)).status_code == 200
        body = {"version": plan["version"], "digest": plan["digest"]}
        internal = "/api/ai/v1/internal/chat/plans/" + plan["plan_id"] + "/verify"
        denied = await client.post(internal, headers=HEADERS, json=body)
        assert denied.status_code == 403
        wrong_key = await client.post(
            internal, headers={**HEADERS, "X-Service-Key": "other-service-key"}, json=body
        )
        assert wrong_key.status_code == 403
        verified = await client.post(
            internal, headers={**HEADERS, "X-Service-Key": WORK_SERVICE_KEY}, json=body
        )
        assert verified.status_code == 200
        assert verified.json()["digest"] == plan["digest"]
        tampered = await client.post(
            internal,
            headers={**HEADERS, "X-Service-Key": WORK_SERVICE_KEY},
            json={**body, "digest": "a" * 64},
        )
        assert tampered.status_code == 409
        revised = await client.post(
            path + "/revisions", headers=HEADERS, json={"actions": plan["actions"]}
        )
        assert revised.status_code == 201
        assert revised.json()["version"] == 2
        assert revised.json()["plan_id"] != plan["plan_id"]
        assert service.gateway.dataset["project"]["id"] == str(chat_payload().project_id)
        assert len(service.plans.repository._plans) == 2
    await service.close()


async def test_chat_verification_without_shared_key_fails_closed():
    service = chat_service()
    app = chat_app(service)
    app.state.work_service_key = None
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            f"/api/ai/v1/internal/chat/plans/{uuid4()}/verify",
            headers={**HEADERS, "X-Service-Key": WORK_SERVICE_KEY},
            json={"version": 1, "digest": "a" * 64},
        )
    assert response.status_code == 403
    await service.close()


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_chat_mock_configuration_never_enables_on_deployed_environments(environment):
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment=environment, mock_test=True)


async def test_chat_answer_preserves_visualizations_over_http_and_sse():
    answer = ChatAnswer(
        kind="answer",
        message="Tổng quan tiến độ đạt 75%.",
        visualizations=[
            KpiGridVisualization(
                type="kpi_grid",
                title="Chỉ số dự án",
                items=[DashboardKpiItem(label="Hoàn thành", value=75, unit="%", tone="success")],
            )
        ],
    )
    service = chat_service(ChatExecutorDouble(answer))
    async with AsyncClient(
        transport=ASGITransport(app=chat_app(service)), base_url="http://test"
    ) as client:
        created = await client.post(
            "/api/ai/v1/chat/turns", headers=HEADERS, json=chat_payload().model_dump(mode="json")
        )
        await finish_chat(service, next(iter(service.turns)))
        fetched = await client.get(created.headers["Location"], headers=HEADERS)
        result = fetched.json()["result"]
        assert result["kind"] == "answer"
        assert result["visualizations"][0]["type"] == "kpi_grid"
        assert result["visualizations"][0]["items"][0]["value"] == 75
        stream = await client.get(created.headers["Location"] + "/events", headers=HEADERS)
        assert "kpi_grid" in stream.text
    await service.close()
