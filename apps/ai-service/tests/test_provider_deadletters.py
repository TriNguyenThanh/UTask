"""Cảnh báo dead-letter khi AI provider không sẵn sàng hoặc mất kết nối."""

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fixtures.chat import ACTOR_ID, chat_payload, finish_chat
from google.adk.models.llm_response import LlmResponse
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import SecretStr

from application.chat import ChatApplicationService
from application.chat_plans import ChatPlanService
from config import Settings
from infrastructure.chat_bootstrap import build_deadletter_components
from infrastructure.chat_context_fixtures import MockChatContextAdapter
from infrastructure.chat_execution import ChatRequestExecutor
from infrastructure.chat_runtime import AdkChatRuntime
from infrastructure.notification_outbox import (
    NotificationOutboxPublisher,
    NotificationOutboxRow,
    PostgresDeadLetterRecorder,
    PostgresNotificationOutbox,
    build_deadletter_envelope,
    build_kafka_producer_config,
)
from models.logging_context import request_id_context
from models.security import Principal
from tests.fixtures.chat_plans import MemoryChatPlanRepository
from tests.test_chat_runtime import ANSWER, ChatModel, tool_call

ACTOR = Principal(ACTOR_ID, "chat-user")
SCHEMA_PATH = (
    Path(__file__).resolve().parents[3]
    / "contracts/events/notification.deadletter.reported.v1.json"
)


class MemoryDeadLetterRecorder:
    def __init__(self, *, error: Exception | None = None):
        self.events: list[dict[str, object]] = []
        self.error = error

    async def record_provider_failure(
        self,
        *,
        failure_id: str,
        error_code: str,
        reference: str,
        attempts: int,
    ) -> None:
        if self.error is not None:
            raise self.error
        self.events.append(
            {
                "failure_id": failure_id,
                "error_code": error_code,
                "reference": reference,
                "attempts": attempts,
            }
        )


def _runtime_chat_service(
    settings: Settings,
    model,
    *,
    deadletters=None,
) -> ChatApplicationService:
    gateway = MockChatContextAdapter(settings)
    plans = ChatPlanService(MemoryChatPlanRepository(), gateway, ttl_seconds=1800)
    runtime = AdkChatRuntime(settings, model)
    return ChatApplicationService(
        ChatRequestExecutor(runtime, gateway),
        gateway,
        plans,
        deadletters=deadletters,
    )


def test_deadletter_envelope_matches_canonical_contract_and_normalizes_trace_id():
    schema = json.loads(SCHEMA_PATH.read_text())
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    turn_id = uuid4()
    event_id, envelope = build_deadletter_envelope(
        failure_id=f"chat-turn:{turn_id}",
        error_code="PROVIDER_UNAVAILABLE",
        reference=f"chat-turn:{turn_id}",
        attempts=2,
        trace_id="non-uuid-request-id",
    )
    validator.validate(envelope)
    assert UUID(envelope["trace_id"])
    assert envelope["producer"] == "ai-service"
    assert envelope["event_id"] == str(event_id)
    same_id, _ = build_deadletter_envelope(
        failure_id=f"chat-turn:{turn_id}",
        error_code="PROVIDER_UNAVAILABLE",
        reference=f"chat-turn:{turn_id}",
        attempts=2,
    )
    assert same_id == event_id


async def test_provider_connection_failure_records_deadletter_without_blocking_turn():
    settings = Settings(_env_file=None, environment="test", mock_test=True)
    recorder = MemoryDeadLetterRecorder()
    service = _runtime_chat_service(
        settings,
        ChatModel([ConnectionError("upstream api-key=super-secret unreachable")]),
        deadletters=recorder,
    )
    turn = await service.create(chat_payload(), ACTOR, "provider-connect-fail")
    await finish_chat(service, turn.turn_id)
    stored = await service.get(turn.turn_id, ACTOR)
    assert stored.status == "failed"
    assert stored.error["code"] == "PROVIDER_UNAVAILABLE"
    assert recorder.events == [
        {
            "failure_id": f"chat-turn:{turn.turn_id}",
            "error_code": "PROVIDER_UNAVAILABLE",
            "reference": f"chat-turn:{turn.turn_id}",
            "attempts": 1,
        }
    ]
    await service.close()


async def test_provider_response_error_and_missing_config_record_deadletter():
    class ErrorResponseModel(ChatModel):
        async def generate_content_async(self, llm_request, stream=False):
            yield LlmResponse(error_code="503", error_message="secret upstream detail")

    settings = Settings(_env_file=None, environment="test", mock_test=True)
    recorder = MemoryDeadLetterRecorder()
    service = _runtime_chat_service(settings, ErrorResponseModel([]), deadletters=recorder)
    first = await service.create(chat_payload(), ACTOR, "provider-response-error")
    await finish_chat(service, first.turn_id)
    assert len(recorder.events) == 1
    assert recorder.events[0]["failure_id"] == f"chat-turn:{first.turn_id}"
    assert recorder.events[0]["attempts"] == 1
    await service.close()

    unconfigured = Settings(
        _env_file=None,
        environment="test",
        mock_test=True,
        model=None,
        llm_api_base=None,
        llm_api_key=None,
    )
    config_recorder = MemoryDeadLetterRecorder()
    unconfigured_service = _runtime_chat_service(
        unconfigured,
        None,
        deadletters=config_recorder,
    )
    second = await unconfigured_service.create(chat_payload(), ACTOR, "provider-config-missing")
    await finish_chat(unconfigured_service, second.turn_id)
    stored = await unconfigured_service.get(second.turn_id, ACTOR)
    assert stored.status == "failed"
    assert stored.error["code"] == "PROVIDER_UNAVAILABLE"
    assert config_recorder.events == [
        {
            "failure_id": f"chat-turn:{second.turn_id}",
            "error_code": "PROVIDER_UNAVAILABLE",
            "reference": f"chat-turn:{second.turn_id}",
            "attempts": 0,
        }
    ]
    await unconfigured_service.close()


async def test_non_connectivity_failures_do_not_record_provider_deadletter():
    settings = Settings(_env_file=None, environment="test", mock_test=True, max_model_calls=1)
    recorder = MemoryDeadLetterRecorder()
    service = _runtime_chat_service(
        settings,
        ChatModel([tool_call("forbidden_http_tool")]),
        deadletters=recorder,
    )
    turn = await service.create(chat_payload(), ACTOR, "disallowed-tool")
    await finish_chat(service, turn.turn_id)
    assert (await service.get(turn.turn_id, ACTOR)).error["code"] == "PROVIDER_UNAVAILABLE"

    budget_service = _runtime_chat_service(
        settings,
        ChatModel([tool_call(), ANSWER]),
        deadletters=recorder,
    )
    budget_turn = await budget_service.create(chat_payload(), ACTOR, "budget-exceeded")
    await finish_chat(budget_service, budget_turn.turn_id)
    assert (await budget_service.get(budget_turn.turn_id, ACTOR)).error["code"] == "BUDGET_EXCEEDED"
    assert recorder.events == []
    await service.close()
    await budget_service.close()


async def test_deadletter_recorder_failure_preserves_turn_error_and_logs_safely(caplog):
    settings = Settings(_env_file=None, environment="test", mock_test=True)
    recorder = MemoryDeadLetterRecorder(error=RuntimeError("database secret dsn"))
    service = _runtime_chat_service(
        settings,
        ChatModel([ConnectionError("provider unreachable")]),
        deadletters=recorder,
    )
    caplog.set_level(logging.WARNING, logger="application.chat")
    turn = await service.create(chat_payload(), ACTOR, "recorder-broken")
    await finish_chat(service, turn.turn_id)
    stored = await service.get(turn.turn_id, ACTOR)
    assert stored.status == "failed"
    assert stored.error["code"] == "PROVIDER_UNAVAILABLE"
    assert "database secret dsn" not in caplog.text
    assert any(
        getattr(r, "ai_event", None) == "chat_deadletter_record_failed" for r in caplog.records
    )
    await service.close()


def test_disabled_flag_returns_no_deadletter_components():
    settings = Settings(
        _env_file=None,
        environment="test",
        mock_test=True,
        notification_requests_enabled=False,
    )
    assert build_deadletter_components(settings, Mock()) == (None, None)


def test_kafka_producer_config_validates_protocol_and_hides_credentials(tmp_path):
    ca_file = tmp_path / "ca.pem"
    ca_file.write_text("fixture-ca")
    settings = Settings(
        _env_file=None,
        environment="test",
        mock_test=True,
        notification_requests_enabled=True,
        kafka_bootstrap_servers="broker.example.invalid:9093",
        kafka_security_protocol="SASL_SSL",
        kafka_sasl_mechanism="SCRAM-SHA-256",
        kafka_sasl_username="ai-user",
        kafka_sasl_password=SecretStr("super-secret-sasl"),
        kafka_ssl_ca_location=str(ca_file),
    )
    config = build_kafka_producer_config(settings)
    assert config["bootstrap.servers"] == "broker.example.invalid:9093"
    assert config["security.protocol"] == "SASL_SSL"
    assert config["sasl.mechanism"] == "SCRAM-SHA-256"
    assert config["ssl.ca.location"] == str(ca_file)
    assert config["enable.idempotence"] is True
    assert config["log_level"] == 0

    missing_ca = settings.model_copy(
        update={"kafka_ssl_ca_location": str(tmp_path / "missing.pem")}
    )
    with pytest.raises(ValueError, match="CA"):
        build_kafka_producer_config(missing_ca)


def test_outbox_publisher_publishes_ack_and_recovers_on_broker_failure():
    class FakeOutbox:
        def __init__(self, events):
            self.pending = list(events)
            self.finished = []

        def claim_next(self):
            return self.pending.pop(0) if self.pending else None

        def finish(self, *, event, acknowledged):
            self.finished.append((event.event_id, acknowledged))
            return 1

    _, envelope = build_deadletter_envelope(
        failure_id="chat-turn:11111111-1111-4111-8111-111111111111",
        error_code="PROVIDER_UNAVAILABLE",
        reference="chat-turn:11111111-1111-4111-8111-111111111111",
        attempts=1,
    )
    claimed = SimpleNamespace(
        event_id=UUID(envelope["event_id"]),
        failure_id=envelope["data"]["failure_id"],
        envelope=envelope,
        lease_id=uuid4(),
        attempts=1,
    )
    settings = Settings(
        _env_file=None,
        environment="test",
        mock_test=True,
        notification_requests_enabled=True,
        notification_requests_topic="utask.notification.requests",
    )

    ack_producer = Mock()
    ack_producer.produce.side_effect = lambda *args, **kwargs: kwargs["on_delivery"](None, None)
    ack_producer.flush.return_value = 0
    outbox = FakeOutbox([claimed])
    publisher = NotificationOutboxPublisher(
        outbox, settings, producer_factory=lambda _cfg: ack_producer
    )
    assert publisher.publish_batch() == 1
    assert outbox.finished == [(claimed.event_id, True)]
    assert ack_producer.produce.call_args.args[0] == "utask.notification.requests"

    fail_producer = Mock()
    fail_producer.produce.side_effect = RuntimeError("broker secret")
    outbox_fail = FakeOutbox([claimed])
    failing_publisher = NotificationOutboxPublisher(
        outbox_fail, settings, producer_factory=lambda _cfg: fail_producer
    )
    assert failing_publisher.publish_batch() == 0
    assert outbox_fail.finished == [(claimed.event_id, False)]


async def test_postgres_outbox_dedupe_lease_fencing_and_cleanup(repository):
    outbox = PostgresNotificationOutbox(repository.sessions)
    recorder = PostgresDeadLetterRecorder(outbox, enabled=True)
    turn_id = uuid4()
    token = request_id_context.set(str(uuid4()))
    try:
        await recorder.record_provider_failure(
            failure_id=f"chat-turn:{turn_id}",
            error_code="PROVIDER_UNAVAILABLE",
            reference=f"chat-turn:{turn_id}",
            attempts=2,
        )
        await recorder.record_provider_failure(
            failure_id=f"chat-turn:{turn_id}",
            error_code="PROVIDER_UNAVAILABLE",
            reference=f"chat-turn:{turn_id}",
            attempts=2,
        )
    finally:
        request_id_context.reset(token)

    with repository.sessions() as session:
        assert session.query(NotificationOutboxRow).count() == 1

    now = datetime.now(UTC)
    first_claim = outbox.claim_next(now=now)
    assert first_claim is not None
    assert outbox.claim_next(now=now) is None

    # Hết lease -> worker khác có thể nhận lại; lease cũ không thể kết thúc.
    reclaimed = outbox.claim_next(now=now + timedelta(minutes=5))
    assert reclaimed is not None
    assert reclaimed.lease_id != first_claim.lease_id
    assert outbox.finish(event=first_claim, acknowledged=True, now=now + timedelta(minutes=5)) == 0

    assert outbox.finish(event=reclaimed, acknowledged=False, now=now + timedelta(minutes=5)) == 1
    assert outbox.claim_next(now=now + timedelta(minutes=5, seconds=1)) is None
    retried = outbox.claim_next(now=now + timedelta(minutes=6))
    assert retried is not None
    assert outbox.finish(event=retried, acknowledged=True, now=now + timedelta(minutes=6)) == 1

    assert outbox.cleanup_published(now + timedelta(days=31), retention_days=30) == 1
    with repository.sessions() as session:
        assert session.query(NotificationOutboxRow).count() == 0


async def test_app_lifespan_starts_and_stops_deadletter_publisher_when_enabled(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock

    import main

    client = Mock(aclose=AsyncMock())
    engine = Mock()
    sessions = Mock()
    started = asyncio.Event()
    stopped = asyncio.Event()

    class StubPublisher:
        async def run_forever(self):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

    monkeypatch.setattr(main.httpx, "AsyncClient", lambda: client)
    monkeypatch.setattr(main, "build_sessions", lambda _settings: (sessions, engine))
    monkeypatch.setattr(
        main,
        "build_deadletter_publisher",
        lambda _settings, _sessions, _deadletters=None: StubPublisher(),
    )
    app = main.create_app(
        Settings(
            _env_file=None,
            environment="test",
            mock_test=True,
            notification_requests_enabled=True,
        )
    )
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(started.wait(), timeout=2)
    assert stopped.is_set()
    engine.dispose.assert_called_once()
