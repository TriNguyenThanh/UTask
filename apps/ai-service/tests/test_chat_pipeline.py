"""HTTP -> application -> ADK thật -> context mock -> PostgreSQL AI thật."""

import json
from uuid import UUID

import yaml
from conftest import ScriptedModel
from fixtures.chat import ChatAuthenticator, chat_payload, finish_chat
from google.genai import types
from httpx import ASGITransport, AsyncClient
from jsonschema import Draft202012Validator

from application.chat import ChatApplicationService
from application.chat_plans import ChatPlanService
from config import Settings
from infrastructure.chat_context_fixtures import MockChatContextAdapter
from infrastructure.chat_execution import ChatRequestExecutor
from infrastructure.chat_plans import ChatPlanRow, PostgresChatPlanRepository
from infrastructure.chat_runtime import AdkChatRuntime
from infrastructure.db.tables import Base
from infrastructure.notification_outbox import NotificationOutboxRow  # noqa: F401
from main import create_app
from scripts.export_chat_contract import SERVICE_ROOT, chat_contract


def test_chat_contract_is_exported_from_current_routes_and_models():
    path = SERVICE_ROOT.parents[1] / "contracts/api/ai-chat-v1.yaml"
    assert yaml.safe_load(path.read_text()) == chat_contract()


async def test_chat_plan_http_adk_postgres_and_contract_without_transcript_persistence(repository):
    settings = Settings(_env_file=None, environment="test", mock_test=True)
    gateway = MockChatContextAdapter(settings)
    plan_repository = PostgresChatPlanRepository(repository.sessions)
    plans = ChatPlanService(plan_repository, gateway, 1800)
    model = ScriptedModel(
        [
            types.Part(function_call=types.FunctionCall(name="get_project_context", args={})),
            types.Part(function_call=types.FunctionCall(name="get_action_permissions", args={})),
            json.dumps(
                {
                    "kind": "plan",
                    "message": "Đề xuất tạo công việc để bạn xem lại.",
                    "actions": [
                        {
                            "type": "create_task",
                            "action_id": "create_task",
                            "fields": {"title": "Kiểm tra phân quyền"},
                        }
                    ],
                }
            ),
        ]
    )
    service = ChatApplicationService(
        ChatRequestExecutor(AdkChatRuntime(settings, model), gateway), gateway, plans
    )
    app = create_app(settings, authenticator=ChatAuthenticator(), chat_application=service)
    payload = chat_payload().model_copy(update={"message": "Nội dung riêng tư không được lưu lại"})
    headers = {"Authorization": "Bearer chat-user", "Idempotency-Key": "pipeline-test"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post(
            "/api/ai/v1/chat/turns", headers=headers, json=payload.model_dump(mode="json")
        )
        assert created.status_code == 202
        await finish_chat(service, UUID(created.json()["turn_id"]))
        result = await client.get(created.headers["Location"], headers=headers)
        assert result.status_code == 200
        body = result.json()
        assert body["status"] == "succeeded", body.get("error")
        assert body["result"]["kind"] == "plan"
        document = chat_contract()
        schema = {
            "$ref": "#/components/schemas/ChatTurnResponse",
            "components": document["components"],
        }
        Draft202012Validator(schema).validate(body)
        plan = body["result"]["plan"]
        with repository.sessions() as session:
            row = session.get(ChatPlanRow, UUID(plan["plan_id"]))
            assert row
            assert row.digest == plan["digest"]
            assert payload.message not in repr(row.actions) + repr(row.snapshots)
            assert "chat-user" not in repr(row.actions)
            assert set(Base.metadata.tables) == {"ai_chat_plan", "ai_notification_outbox"}
    await service.close()
