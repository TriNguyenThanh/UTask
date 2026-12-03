"""Kiểm tra cấu hình log JSON, allowlist metadata và chẩn đoán lỗi không lộ dữ liệu nhạy cảm."""

import io
import json
import logging
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from conftest import AllowAuthorizer, FakeAuthenticator, identity_transport
from fixtures.chat import (
    ACTOR_ID,
    PROJECT_ID,
    ChatExecutorDouble,
    chat_payload,
    chat_service,
    finish_chat,
)
from google.adk.models import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from httpx import ASGITransport, AsyncClient
from pydantic import PrivateAttr, ValidationError

from application.dispatch import RequestDispatcher
from application.execution import RequestWorker
from application.ports import Delivery, StoredRequest
from config import Settings
from context.chat_tools import ChatContextToolPool
from errors import ServiceError
from infrastructure.chat_context_fixtures import MockChatContextAdapter
from infrastructure.chat_runtime import AdkChatRuntime
from infrastructure.observability import (
    SERVICE_LOG_NAMESPACES,
    ServiceJsonFormatter,
    configure_service_logging,
)
from infrastructure.security import JwtAuthenticator
from main import create_app
from models import RunningAiResponse
from models.chat import ChatPlanOutput, CreateTaskAction, SprintTarget, TaskCreateFields
from models.logging_context import bind_request_id, log_event
from models.security import Principal


@pytest.fixture
def restore_service_logging():
    root = logging.getLogger()
    before_handlers = list(root.handlers)
    before_levels = {name: logging.getLogger(name).level for name in SERVICE_LOG_NAMESPACES}
    yield
    for handler in list(root.handlers):
        if handler not in before_handlers:
            root.removeHandler(handler)
    for name, level in before_levels.items():
        logging.getLogger(name).setLevel(level)


def _events(caplog, event_name: str | None = None) -> list[logging.LogRecord]:
    records = [r for r in caplog.records if hasattr(r, "ai_event")]
    if event_name is None:
        return records
    return [r for r in records if getattr(r, "ai_event", None) == event_name]


@pytest.mark.parametrize(
    "raw,expected",
    [("debug", "DEBUG"), (" info ", "INFO"), ("WARNING", "WARNING"), ("error", "ERROR")],
)
def test_log_level_normalizes_and_rejects_invalid_values(raw, expected):
    assert Settings(_env_file=None, log_level=raw).log_level == expected
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="TRACE")


def test_service_json_formatter_emits_allowlisted_metadata_only():
    logger = logging.getLogger("application.chat_plans")
    record = logging.LogRecord(
        "application.chat_plans", logging.INFO, "", 0, "raw-secret", (), None
    )
    record.ai_event = "chat_plan_rejected"
    record.ai_fields = {
        "request_id": "req-123",
        "reason": "active_sprint_missing_scope_change_reason",
        "ignored_secret": "do-not-emit",
    }
    record.secret_attr = "never-appear"
    formatted = json.loads(ServiceJsonFormatter().format(record))
    assert formatted["level"] == "INFO"
    assert formatted["logger"] == "application.chat_plans"
    assert formatted["event"] == "chat_plan_rejected"
    assert formatted["request_id"] == "req-123"
    assert formatted["reason"] == "active_sprint_missing_scope_change_reason"
    assert "ignored_secret" not in formatted
    assert "secret_attr" not in formatted
    assert "raw-secret" not in json.dumps(formatted)

    # Kiểm tra helper log_event lọc ngoài allowlist trước khi phát record.
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(ServiceJsonFormatter())
    logger.addHandler(handler)
    original_level, original_propagate = logger.level, logger.propagate
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        with bind_request_id("trace-xyz"):
            log_event(
                logger,
                logging.INFO,
                "chat_turn_started",
                turn_id="turn-1",
                prompt="secret user message",
            )
    finally:
        logger.removeHandler(handler)
        logger.setLevel(original_level)
        logger.propagate = original_propagate
    emitted = json.loads(stream.getvalue().strip())
    assert emitted["request_id"] == "trace-xyz"
    assert emitted["turn_id"] == "turn-1"
    assert "prompt" not in emitted
    assert "secret user message" not in stream.getvalue()


async def test_configure_service_logging_is_idempotent_and_preserves_chat_privacy(
    restore_service_logging, monkeypatch
):
    configure_service_logging("DEBUG")
    configure_service_logging("INFO")
    root = logging.getLogger()
    handlers = [h for h in root.handlers if getattr(h, "ai_service_handler", False)]
    assert len(handlers) == 1
    assert logging.getLogger("application").level == logging.INFO

    stream = io.StringIO()
    monkeypatch.setattr(handlers[0], "stream", stream)

    class _LeakySdkModel(BaseLlm):
        _step: int = PrivateAttr(default=0)

        def __init__(self):
            super().__init__(model="test-chat")

        async def generate_content_async(self, llm_request, stream=False):
            logging.getLogger("LiteLLM").debug("secret-sdk-transcript")
            self._step += 1
            text = (
                '{"kind":"answer","message":"Dự án hoạt động bình thường."}'
                if self._step > 1
                else ""
            )
            if self._step == 1:
                content = types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(name="get_project_context", args={})
                        )
                    ],
                )
            else:
                content = types.Content(role="model", parts=[types.Part(text=text)])
            yield LlmResponse(
                content=content,
                usage_metadata=types.GenerateContentResponseUsageMetadata(
                    candidates_token_count=10
                ),
            )

    settings = Settings(_env_file=None, environment="test", mock_test=True, log_level="DEBUG")
    configure_service_logging("DEBUG")
    gateway = MockChatContextAdapter(settings)
    pool = ChatContextToolPool(gateway, Principal(ACTOR_ID, "chat-user"), PROJECT_ID, 5)
    result = await AdkChatRuntime(settings, _LeakySdkModel()).run(chat_payload(), pool)
    assert result.kind == "answer"
    logged = stream.getvalue()
    assert "secret-sdk-transcript" not in logged
    assert "chat_runtime_started" in logged
    assert "chat_runtime_succeeded" in logged


async def test_http_middleware_and_error_handlers_log_safe_diagnostics(
    restore_service_logging, caplog
):
    caplog.set_level(logging.DEBUG)

    class MixedApplication:
        async def get_request(self, request_id, *, principal):
            raise ValueError("token/database secret")

        async def create_request(self, payload, *, principal, idempotency_key):
            raise ServiceError(
                "PLAN_INVALID", "Kế hoạch sai.", 422, details={"reason": "test_reason"}
            )

    app = create_app(
        settings=Settings(_env_file=None, log_level="DEBUG"),
        application=MixedApplication(),
        authenticator=FakeAuthenticator(),
    )
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        trace = str(uuid4())
        health = await client.get("/healthz", headers={"X-Request-ID": trace})
        assert health.status_code == 200
        bad = await client.post(
            "/api/ai/v1/requests",
            headers={"Authorization": "Bearer owner", "X-Request-ID": trace},
            json={"intent": "unknown", "input": {"secret_field": "sensitive-input"}},
        )
        assert bad.status_code == 422
        broken = await client.get(
            f"/api/ai/v1/requests/{uuid4()}",
            headers={"Authorization": "Bearer owner", "X-Request-ID": trace},
        )
        assert broken.status_code == 500

    assert "token/database secret" not in caplog.text
    assert "sensitive-input" not in caplog.text
    health_log = next(
        r
        for r in _events(caplog, "http_request_completed")
        if r.ai_fields.get("path") == "/healthz"
    )
    assert health_log.levelno == logging.DEBUG
    validation_log = _events(caplog, "http_validation_error")[0]
    assert validation_log.ai_fields["error_code"] == "INVALID_INPUT"
    assert validation_log.ai_fields["request_id"] == trace
    assert validation_log.ai_fields["fields"]
    internal_log = _events(caplog, "http_unhandled_exception")[0]
    assert internal_log.ai_fields["exc_type"] == "ValueError"
    assert internal_log.ai_fields["frames"]


async def test_chat_plan_rejection_and_turn_failure_log_reasons_without_client_content(
    restore_service_logging, caplog
):
    caplog.set_level(logging.INFO)
    configure_service_logging("INFO")
    service = chat_service()
    principal = Principal(ACTOR_ID, "chat-user")
    active_sprint = next(
        row for row in service.gateway.dataset["sprints"] if row["status"] == "ACTIVE"
    )
    action = CreateTaskAction(
        type="create_task",
        action_id="add_to_active_sprint",
        fields=TaskCreateFields(
            title="Nội dung bí mật không được lên log",
            sprint=SprintTarget(
                kind="sprint",
                sprint_id=active_sprint["id"],
                version=active_sprint["version"],
            ),
        ),
    )
    bad_plan_output = ChatPlanOutput(
        kind="plan",
        message="Đề xuất thêm task vào sprint đang chạy.",
        actions=[action],
    )
    failing_service = chat_service(ChatExecutorDouble(bad_plan_output))
    with bind_request_id("turn-trace-1"):
        turn = await failing_service.create(chat_payload(), principal, "plan-invalid-key")
        await finish_chat(failing_service, turn.turn_id)
    stored = await failing_service.get(turn.turn_id, principal)
    assert stored.status == "failed"
    assert stored.error["code"] == "PLAN_INVALID"

    reject_record = _events(caplog, "chat_plan_rejected")[0]
    assert reject_record.ai_fields["error_code"] == "PLAN_INVALID"
    assert reject_record.ai_fields["reason"] == "active_sprint_missing_scope_change_reason"
    assert reject_record.ai_fields["action_id"] == "add_to_active_sprint"
    assert reject_record.ai_fields["request_id"] == "turn-trace-1"

    turn_failed = _events(caplog, "chat_turn_failed")[0]
    assert turn_failed.ai_fields["error_code"] == "PLAN_INVALID"
    assert turn_failed.ai_fields["turn_id"] == str(turn.turn_id)
    assert "Nội dung bí mật" not in caplog.text

    # Trường hợp lỗi runtime bất ngờ vẫn log frame an toàn, không lộ chuỗi ngoại lệ.
    broken_service = chat_service(ChatExecutorDouble(error=ValueError("secret transcript raw")))
    broken_turn = await broken_service.create(chat_payload(), principal, "broken-key")
    await finish_chat(broken_service, broken_turn.turn_id)
    internal_record = _events(caplog, "chat_turn_internal_error")[0]
    assert internal_record.ai_fields["exc_type"] == "ValueError"
    assert internal_record.ai_fields["frames"]
    assert "secret transcript raw" not in caplog.text
    await service.close()
    await failing_service.close()
    await broken_service.close()


async def test_worker_auth_and_dispatcher_log_diagnostics_safely(
    payload, restore_service_logging, caplog
):
    caplog.set_level(logging.INFO)
    configure_service_logging("INFO")
    rid = uuid4()
    now = datetime.now(UTC)
    stored = StoredRequest(
        rid,
        "owner",
        payload,
        RunningAiResponse(
            request_id=rid,
            intent=payload.intent,
            status="running",
            output_schema_version=payload.output_schema_version,
            created_at=now,
        ),
        "secret-bearer-token",
        uuid4(),
        now + timedelta(seconds=30),
    )
    repository = Mock(claim=Mock(return_value=stored), stage_completion=Mock(return_value=True))
    executor = Mock(execute=AsyncMock(side_effect=RuntimeError("secret worker detail")))
    worker = RequestWorker(
        repository,
        Mock(authenticate=AsyncMock(return_value=Principal("owner", "secret-bearer-token"))),
        AllowAuthorizer(),
        executor,
    )
    with bind_request_id(str(rid)):
        assert await worker.execute(rid)

    worker_error = _events(caplog, "worker_request_internal_error")[0]
    assert worker_error.ai_fields["request_id"] == str(rid)
    assert worker_error.ai_fields["exc_type"] == "RuntimeError"
    assert worker_error.ai_fields["frames"]
    assert "secret worker detail" not in caplog.text
    assert "secret-bearer-token" not in caplog.text

    # Auth invalid token log lý do mà không lộ token.
    auth = JwtAuthenticator(
        Settings(_env_file=None, jwt_issuer="utask", jwt_audience="ai", identity_service_key="k"),
        transport=identity_transport({"keys": []}),
    )
    with pytest.raises(ServiceError):
        await auth.authenticate("secret.jwt.payload")
    auth_log = _events(caplog, "auth_failed")[0]
    assert auth_log.ai_fields["reason"] == "jwt_verification_failed"
    assert "secret.jwt.payload" not in caplog.text

    # Dispatcher im lặng khi không có delivery, log khi giao thất bại.
    before_count = len(_events(caplog))
    empty_repo = Mock(expire=Mock(), deliveries=Mock(return_value=[]))
    assert RequestDispatcher(empty_repo, Mock()).dispatch_once() == 0
    assert len(_events(caplog)) == before_count

    failed_delivery = Delivery(request_id=rid, token=uuid4(), attempts=1)
    failing_repo = Mock(
        expire=Mock(),
        deliveries=Mock(return_value=[failed_delivery]),
        delivery_failed=Mock(),
    )
    publisher = Mock(publish=Mock(side_effect=ConnectionError("redis://secret")))
    assert RequestDispatcher(failing_repo, publisher).dispatch_once() == 1
    dispatch_err = _events(caplog, "dispatch_delivery_failed")[0]
    assert dispatch_err.ai_fields["request_id"] == str(rid)
    assert dispatch_err.ai_fields["exc_type"] == "ConnectionError"
    assert "redis://secret" not in caplog.text
