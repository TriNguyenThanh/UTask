"""Chỉ lưu hành động và metadata kế hoạch trong database AI."""

from copy import deepcopy
from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, Text, delete, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.db.tables import Base
from models.chat import StoredChatPlan


class ChatPlanRow(Base):
    __tablename__ = "ai_chat_plan"
    __table_args__ = (
        Index("ix_ai_chat_plan_owner_project", "owner", "project_id"),
        Index("ix_ai_chat_plan_expiry", "expires_at", "plan_id"),
        CheckConstraint("version > 0", name="ck_ai_chat_plan_version"),
        CheckConstraint("expires_at > created_at", name="ck_ai_chat_plan_dates"),
        CheckConstraint("digest ~ '^[0-9a-f]{64}$'", name="ck_ai_chat_plan_digest"),
    )
    plan_id: Mapped[UUID] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(Text)
    project_id: Mapped[UUID]
    version: Mapped[int] = mapped_column(Integer)
    digest: Mapped[str] = mapped_column(Text)
    actions: Mapped[list] = mapped_column(JSONB)
    snapshots: Mapped[list] = mapped_column(JSONB)
    source_versions: Mapped[list] = mapped_column(JSONB)
    parent_plan_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PostgresChatPlanRepository:
    def __init__(self, session_factory):
        self.sessions = session_factory

    def put(self, plan: StoredChatPlan) -> None:
        with self.sessions.begin() as session:
            values = plan.model_dump(
                mode="python", exclude={"actions", "snapshots", "source_versions"}
            )
            structured = plan.model_dump(mode="json", exclude_unset=True)
            for name in ("actions", "snapshots", "source_versions"):
                values[name] = structured[name]
            session.add(ChatPlanRow(**values))

    def get(self, plan_id: UUID) -> StoredChatPlan | None:
        with self.sessions() as session:
            row = session.get(ChatPlanRow, plan_id)
            if row is None:
                return None
            return StoredChatPlan.model_validate(
                {name: deepcopy(getattr(row, name)) for name in StoredChatPlan.model_fields}
            )

    def cleanup_expired(self, now: datetime, limit=500) -> int:
        if not 1 <= limit <= 5000:
            raise ValueError("Giới hạn xóa phải nằm trong khoảng 1 đến 5000.")
        with self.sessions.begin() as session:
            expired = (
                select(ChatPlanRow.plan_id)
                .where(ChatPlanRow.expires_at <= now)
                .order_by(ChatPlanRow.expires_at, ChatPlanRow.plan_id)
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
            return session.execute(
                delete(ChatPlanRow).where(ChatPlanRow.plan_id.in_(expired))
            ).rowcount
