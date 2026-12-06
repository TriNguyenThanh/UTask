"""Kho kế hoạch trong bộ nhớ chỉ dùng trong kiểm thử."""

from datetime import datetime
from uuid import UUID

from application.chat_plans import plan_error
from models.chat import StoredChatPlan


class MemoryChatPlanRepository:
    def __init__(self):
        self._plans = {}

    def put(self, plan: StoredChatPlan) -> None:
        if plan.plan_id in self._plans:
            raise plan_error("PLAN_MISMATCH", 409)
        self._plans[plan.plan_id] = plan.model_copy(deep=True)

    def get(self, plan_id: UUID) -> StoredChatPlan | None:
        plan = self._plans.get(plan_id)
        return plan.model_copy(deep=True) if plan is not None else None

    def cleanup_expired(self, now: datetime, limit=500) -> int:
        ids = sorted(
            (p.plan_id for p in self._plans.values() if p.expires_at <= now),
            key=lambda key: (self._plans[key].expires_at, str(key)),
        )[:limit]
        for key in ids:
            del self._plans[key]
        return len(ids)
