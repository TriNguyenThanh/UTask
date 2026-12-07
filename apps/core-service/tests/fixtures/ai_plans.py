"""Fake AI chat plan verification adapter matching infrastructure.ai."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from django.utils import timezone

from common.errors import CoreAPIError
from infrastructure.ai import verified_chat_plan_from_data


class FakeChatPlans:
    """In-memory fake compatible with infrastructure.ai.RemoteChatPlans."""

    accepts_bearer = True
    plans: dict[UUID, dict[str, Any]] = {}
    calls: list[dict[str, Any]] = []
    fail_with: Exception | None = None

    @classmethod
    def reset(cls) -> None:
        cls.plans = {}
        cls.calls = []
        cls.fail_with = None

    @classmethod
    def register(
        cls,
        *,
        plan_id: UUID,
        project_id: UUID,
        version: int = 1,
        digest: str = "a" * 64,
        actions: list[dict[str, Any]],
        snapshots: list[dict[str, Any]] | None = None,
        source_versions: list[dict[str, Any]] | None = None,
        parent_plan_id: UUID | None = None,
        expires_delta: timedelta = timedelta(minutes=30),
    ) -> dict[str, Any]:
        now = timezone.now()
        payload = {
            "plan_id": str(plan_id),
            "project_id": str(project_id),
            "version": version,
            "digest": digest,
            "actions": actions,
            "snapshots": snapshots or [],
            "source_versions": source_versions or [],
            "parent_plan_id": str(parent_plan_id) if parent_plan_id else None,
            "created_at": now.isoformat(),
            "expires_at": (now + expires_delta).isoformat(),
        }
        cls.plans[UUID(str(plan_id))] = payload
        return payload

    def verify(self, *, project_id, plan_id, version, digest, bearer=None, trace_id=None):
        self.calls.append(
            {
                "project_id": UUID(str(project_id)),
                "plan_id": UUID(str(plan_id)),
                "version": version,
                "digest": digest,
                "bearer": bearer,
                "trace_id": trace_id,
            }
        )
        if self.fail_with is not None:
            raise self.fail_with
        payload = self.plans.get(UUID(str(plan_id)))
        if payload is None:
            raise CoreAPIError("PLAN_NOT_FOUND", "Không tìm thấy kế hoạch được yêu cầu.", 404)
        proof = verified_chat_plan_from_data(payload)
        if (
            proof.project_id != UUID(str(project_id))
            or proof.version != version
            or proof.digest != digest
        ):
            raise CoreAPIError(
                "PLAN_MISMATCH",
                "Thông tin hoặc phiên bản kế hoạch không khớp với bản đã xác nhận.",
                409,
            )
        if proof.expires_at <= timezone.now():
            raise CoreAPIError(
                "PLAN_EXPIRED",
                "Kế hoạch đã hết hạn. Vui lòng tạo lại đề xuất mới.",
                409,
            )
        return proof
