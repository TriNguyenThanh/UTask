"""Outbox PostgreSQL bền vững và publisher nền phát dead-letter tới Notification."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Text,
    delete,
    or_,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import Mapped, mapped_column

from config import Settings
from infrastructure.db.tables import Base
from models.logging_context import log_event, request_id_context

logger = logging.getLogger(__name__)

_ERROR_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,79}$")
_REFERENCE_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:/@# -]{0,199}$")
_LEASE_SECONDS = 120
_PUBLISH_BUDGET_SECONDS = 20.0
_CONNECT_RESERVE_SECONDS = 4.0


class NotificationOutboxRow(Base):
    """Bản ghi dead-letter chờ phát qua Kafka; không chứa prompt, context hay secret."""

    __tablename__ = "ai_notification_outbox"
    __table_args__ = (
        Index(
            "ix_ai_notification_outbox_pending",
            "available_at",
            "created_at",
            "event_id",
            postgresql_where=text("state IN ('PENDING', 'PUBLISHING')"),
        ),
        Index(
            "ix_ai_notification_outbox_published",
            "published_at",
            "event_id",
            postgresql_where=text("state = 'PUBLISHED'"),
        ),
        CheckConstraint(
            "state IN ('PENDING', 'PUBLISHING', 'PUBLISHED')",
            name="ck_ai_notification_outbox_state",
        ),
        CheckConstraint("attempts >= 0", name="ck_ai_notification_outbox_attempts"),
        CheckConstraint(
            "(state = 'PUBLISHING' AND lease_id IS NOT NULL AND lease_until IS NOT NULL) "
            "OR (state <> 'PUBLISHING' AND lease_id IS NULL AND lease_until IS NULL)",
            name="ck_ai_notification_outbox_lease",
        ),
    )

    event_id: Mapped[UUID] = mapped_column(primary_key=True)
    failure_id: Mapped[str] = mapped_column(Text, unique=True)
    envelope: Mapped[dict] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(Text, default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_id: Mapped[UUID | None] = mapped_column(default=None)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_error_code: Mapped[str] = mapped_column(Text, default="")


@dataclass(frozen=True)
class ClaimedOutboxEvent:
    event_id: UUID
    failure_id: str
    envelope: dict[str, object]
    lease_id: UUID
    attempts: int


def _normalize_trace_id(trace_id: str | None) -> str:
    if trace_id:
        try:
            return str(UUID(trace_id))
        except ValueError:
            pass
    return str(uuid4())


def build_deadletter_envelope(
    *,
    failure_id: str,
    error_code: str,
    reference: str,
    attempts: int,
    trace_id: str | None = None,
    occurred_at: datetime | None = None,
) -> tuple[UUID, dict[str, object]]:
    """Tạo envelope hợp lệ theo hợp đồng `notification.deadletter.reported.v1`."""
    if not isinstance(failure_id, str) or not 1 <= len(failure_id) <= 200:
        raise ValueError("failure_id không hợp lệ")
    if not isinstance(error_code, str) or not _ERROR_CODE_RE.fullmatch(error_code):
        raise ValueError("error_code không hợp lệ")
    if not isinstance(reference, str) or not _REFERENCE_RE.fullmatch(reference):
        raise ValueError("reference không hợp lệ")
    if type(attempts) is not int or not 0 <= attempts <= 2_147_483_647:
        raise ValueError("attempts không hợp lệ")

    now = occurred_at or datetime.now(UTC)
    event_id = uuid5(NAMESPACE_URL, f"utask:ai:deadletter:{failure_id}")
    envelope: dict[str, object] = {
        "event_id": str(event_id),
        "event_type": "notification.deadletter.reported",
        "event_version": 1,
        "producer": "ai-service",
        "occurred_at": now.isoformat(),
        "trace_id": _normalize_trace_id(trace_id),
        "data": {
            "failure_id": failure_id,
            "error_code": error_code,
            "reference": reference,
            "attempts": attempts,
        },
    }
    return event_id, envelope


def build_kafka_producer_config(settings: Settings) -> dict[str, object]:
    """Dựng cấu hình Kafka an toàn; không log chuỗi kết nối hay credential."""
    bootstrap = settings.kafka_bootstrap_servers.strip()
    if not bootstrap:
        raise ValueError("KAFKA_BOOTSTRAP_SERVERS là bắt buộc")
    protocol = settings.kafka_security_protocol.strip().upper()
    if protocol not in {"PLAINTEXT", "SSL", "SASL_PLAINTEXT", "SASL_SSL"}:
        raise ValueError("KAFKA_SECURITY_PROTOCOL không được hỗ trợ")
    config: dict[str, object] = {
        "bootstrap.servers": bootstrap,
        "security.protocol": protocol,
        "enable.idempotence": True,
        "acks": "all",
        "max.in.flight.requests.per.connection": 5,
        "message.timeout.ms": 15000,
        # Chặn librdkafka ghi cấu hình kết nối/credential ra stderr.
        "log_level": 0,
    }
    if protocol.startswith("SASL_"):
        mechanism = settings.kafka_sasl_mechanism.strip().upper()
        if mechanism not in {"PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512"}:
            raise ValueError("KAFKA_SASL_MECHANISM không được hỗ trợ")
        username = (settings.kafka_sasl_username or "").strip()
        password = (
            settings.kafka_sasl_password.get_secret_value() if settings.kafka_sasl_password else ""
        )
        if not username or not password.strip():
            raise ValueError("Cấu hình SASL yêu cầu KAFKA_SASL_USERNAME và KAFKA_SASL_PASSWORD")
        config.update(
            {
                "sasl.mechanism": mechanism,
                "sasl.username": username,
                "sasl.password": password,
            }
        )
    if protocol in {"SSL", "SASL_SSL"} and settings.kafka_ssl_ca_location:
        ca_path = settings.kafka_ssl_ca_location.strip()
        if ca_path:
            if not Path(ca_path).is_file():
                raise ValueError("Không tìm thấy tệp CA cho Kafka TLS")
            config["ssl.ca.location"] = ca_path
    return config


class PostgresNotificationOutbox:
    """Kho outbox PostgreSQL dùng chung cơ chế claim/lease và backoff với các service khác."""

    def __init__(self, session_factory):
        self.sessions = session_factory

    def record(
        self,
        *,
        failure_id: str,
        error_code: str,
        reference: str,
        attempts: int,
        trace_id: str | None = None,
        now: datetime | None = None,
    ) -> UUID:
        stamp = now or datetime.now(UTC)
        event_id, envelope = build_deadletter_envelope(
            failure_id=failure_id,
            error_code=error_code,
            reference=reference,
            attempts=attempts,
            trace_id=trace_id,
            occurred_at=stamp,
        )
        with self.sessions.begin() as session:
            statement = (
                insert(NotificationOutboxRow)
                .values(
                    event_id=event_id,
                    failure_id=failure_id,
                    envelope=envelope,
                    state="PENDING",
                    attempts=0,
                    lease_id=None,
                    lease_until=None,
                    available_at=stamp,
                    created_at=stamp,
                    published_at=None,
                    last_error_code="",
                )
                .on_conflict_do_nothing(index_elements=["failure_id"])
            )
            session.execute(statement)
        return event_id

    def claim_next(self, *, now: datetime | None = None) -> ClaimedOutboxEvent | None:
        stamp = now or datetime.now(UTC)
        with self.sessions.begin() as session:
            row = session.scalars(
                select(NotificationOutboxRow)
                .where(
                    or_(
                        (NotificationOutboxRow.state == "PENDING")
                        & (NotificationOutboxRow.available_at <= stamp),
                        (NotificationOutboxRow.state == "PUBLISHING")
                        & (NotificationOutboxRow.lease_until <= stamp),
                    )
                )
                .order_by(
                    NotificationOutboxRow.available_at,
                    NotificationOutboxRow.created_at,
                    NotificationOutboxRow.event_id,
                )
                .limit(1)
                .with_for_update(skip_locked=True)
            ).first()
            if row is None:
                return None
            row.state = "PUBLISHING"
            row.lease_id = uuid4()
            row.lease_until = stamp + timedelta(seconds=_LEASE_SECONDS)
            row.attempts += 1
            return ClaimedOutboxEvent(
                event_id=row.event_id,
                failure_id=row.failure_id,
                envelope=dict(row.envelope),
                lease_id=row.lease_id,
                attempts=row.attempts,
            )

    def finish(
        self,
        *,
        event: ClaimedOutboxEvent,
        acknowledged: bool,
        now: datetime | None = None,
    ) -> int:
        stamp = now or datetime.now(UTC)
        values: dict[str, object] = {"lease_id": None, "lease_until": None}
        if acknowledged:
            values.update(state="PUBLISHED", published_at=stamp, last_error_code="")
        else:
            backoff = min(300, 2 ** min(event.attempts, 9))
            values.update(
                state="PENDING",
                last_error_code="PUBLISH_FAILED",
                available_at=stamp + timedelta(seconds=backoff),
            )
        with self.sessions.begin() as session:
            result = session.execute(
                update(NotificationOutboxRow)
                .where(
                    NotificationOutboxRow.event_id == event.event_id,
                    NotificationOutboxRow.state == "PUBLISHING",
                    NotificationOutboxRow.lease_id == event.lease_id,
                    NotificationOutboxRow.lease_until > stamp,
                )
                .values(**values)
            )
            return result.rowcount

    def cleanup_published(
        self,
        now: datetime,
        *,
        retention_days: int = 30,
        limit: int = 500,
    ) -> int:
        if not 1 <= limit <= 5000:
            raise ValueError("Giới hạn xóa phải nằm trong khoảng 1 đến 5000.")
        cutoff = now - timedelta(days=retention_days)
        with self.sessions.begin() as session:
            expired = (
                select(NotificationOutboxRow.event_id)
                .where(
                    NotificationOutboxRow.state == "PUBLISHED",
                    NotificationOutboxRow.published_at <= cutoff,
                )
                .order_by(NotificationOutboxRow.published_at, NotificationOutboxRow.event_id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            return session.execute(
                delete(NotificationOutboxRow).where(NotificationOutboxRow.event_id.in_(expired))
            ).rowcount


class PostgresDeadLetterRecorder:
    """Adapter bất đồng bộ ghi nhận lỗi provider vào outbox mà không chặn event loop."""

    def __init__(
        self,
        outbox: PostgresNotificationOutbox,
        *,
        enabled: bool,
        wake_event: asyncio.Event | None = None,
    ):
        self.outbox = outbox
        self.enabled = enabled
        self.wake_event = wake_event

    async def record_provider_failure(
        self,
        *,
        failure_id: str,
        error_code: str,
        reference: str,
        attempts: int,
    ) -> None:
        if not self.enabled:
            return
        trace_id = request_id_context.get()
        await asyncio.to_thread(
            self.outbox.record,
            failure_id=failure_id,
            error_code=error_code,
            reference=reference,
            attempts=attempts,
            trace_id=trace_id,
        )
        if self.wake_event is not None:
            self.wake_event.set()


class NotificationOutboxPublisher:
    """Tác vụ nền phát bản ghi outbox lên topic `utask.notification.requests`."""

    def __init__(
        self,
        outbox: PostgresNotificationOutbox,
        settings: Settings,
        *,
        producer_factory=None,
        wake_event: asyncio.Event | None = None,
        poll_interval: float = 5.0,
    ):
        self.outbox = outbox
        self.settings = settings
        self.producer_factory = producer_factory
        self.wake_event = wake_event or asyncio.Event()
        self.poll_interval = poll_interval

    def publish_batch(self) -> int:
        if not self.settings.notification_requests_enabled:
            return 0
        producer_factory = self.producer_factory
        if producer_factory is None:
            from confluent_kafka import Producer

            producer_factory = Producer
        config = build_kafka_producer_config(self.settings)
        topic = self.settings.notification_requests_topic
        deadline = time.monotonic() + _PUBLISH_BUDGET_SECONDS
        producer = None
        published = 0
        for _ in range(self.settings.deadletter_publish_batch_size):
            if deadline - time.monotonic() <= _CONNECT_RESERVE_SECONDS:
                break
            event = self.outbox.claim_next()
            if event is None:
                break
            delivered: list[object] = []
            acknowledged = False
            try:
                if producer is None:
                    producer = producer_factory(config)
                producer.produce(
                    topic,
                    key=event.failure_id.encode(),
                    value=json.dumps(event.envelope, separators=(",", ":")).encode(),
                    on_delivery=lambda error, _message, result=delivered: result.append(error),
                )
                budget = min(16.0, deadline - time.monotonic() - _CONNECT_RESERVE_SECONDS)
                if budget <= 0:
                    raise TimeoutError
                remaining = producer.flush(budget)
                acknowledged = not remaining and bool(delivered) and delivered[0] is None
            except Exception as exc:
                log_event(
                    logger,
                    logging.WARNING,
                    "chat_deadletter_publish_failed",
                    failure_id=event.failure_id,
                    exc_type=type(exc).__name__,
                )
                acknowledged = False
            completed = self.outbox.finish(event=event, acknowledged=acknowledged)
            if acknowledged:
                published += completed
            else:
                break
        if published:
            log_event(
                logger,
                logging.INFO,
                "chat_deadletter_published",
                published_count=published,
            )
        return published

    def cleanup_published(self) -> int:
        return self.outbox.cleanup_published(
            datetime.now(UTC),
            retention_days=self.settings.deadletter_retention_days,
        )

    async def run_forever(self) -> None:
        last_cleanup = 0.0
        while True:
            self.wake_event.clear()
            try:
                await asyncio.to_thread(self.publish_batch)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log_event(
                    logger,
                    logging.WARNING,
                    "chat_deadletter_publish_failed",
                    exc_type=type(exc).__name__,
                )
            now_monotonic = time.monotonic()
            if now_monotonic - last_cleanup >= 3600.0:
                last_cleanup = now_monotonic
                try:
                    removed = await asyncio.to_thread(self.cleanup_published)
                    if removed:
                        log_event(
                            logger,
                            logging.DEBUG,
                            "chat_deadletter_cleanup",
                            deleted=removed,
                            limit=500,
                        )
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    log_event(
                        logger,
                        logging.WARNING,
                        "chat_deadletter_cleanup_failed",
                        exc_type=type(exc).__name__,
                    )
            with suppress(TimeoutError):
                await asyncio.wait_for(self.wake_event.wait(), timeout=self.poll_interval)
