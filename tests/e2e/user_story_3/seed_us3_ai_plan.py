"""Seed hai bản ghi kế hoạch AI bất biến vào ai_chat_plan cho E2E full-stack US3.

Chạy bên trong container ai-service qua:
    docker exec -i -e US3_PROJECT_ID=... -e US3_OWNER_ID=... -e US3_TODO_STATE_ID=... \
      utask-ai-service-1 /app/.venv/bin/python - < seed_us3_ai_plan.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

APP_SRC = Path("/app/src")
if APP_SRC.is_dir() and str(APP_SRC) not in sys.path:
    sys.path.insert(0, str(APP_SRC))

from application.chat_plans import plan_digest  # noqa: E402
from models.chat import (  # noqa: E402
    ACTIONS_ADAPTER,
    ActionSnapshot,
    PlanSourceVersion,
    StoredChatPlan,
)

from config import Settings  # noqa: E402
from infrastructure.bootstrap import build_sessions  # noqa: E402
from infrastructure.chat_plans import PostgresChatPlanRepository  # noqa: E402

AI_PLAN_START_MARKER = "__UTASK_US3_AI_PLAN_START__"
AI_PLAN_END_MARKER = "__UTASK_US3_AI_PLAN_END__"


def _build_and_store_plan(
    repo: PostgresChatPlanRepository,
    *,
    project_id: UUID,
    owner_id: str,
    todo_state_id: UUID,
    action_id: str,
    title: str,
    now: datetime,
    due_date: str,
) -> dict:
    raw_actions = [
        {
            "action_id": action_id,
            "type": "create_task",
            "fields": {
                "title": title,
                "type": "TASK",
                "priority": "HIGH",
                "story_points": 3,
                "due_date": due_date,
                "state_id": str(todo_state_id),
                "acceptance_criteria": "Kiểm tra Leader và Member",
            },
        }
    ]
    actions = ACTIONS_ADAPTER.validate_python(raw_actions)
    action = actions[0]
    snapshot_after = action.fields.model_dump(mode="json", exclude_unset=False)
    snapshots = (ActionSnapshot(action_id=action.action_id, before={}, after=snapshot_after),)
    source_versions = (PlanSourceVersion(domain="project", id=project_id, version=1),)

    draft_plan = StoredChatPlan(
        plan_id=uuid4(),
        owner=owner_id,
        project_id=project_id,
        version=1,
        digest="0" * 64,
        actions=tuple(actions),
        snapshots=snapshots,
        source_versions=source_versions,
        parent_plan_id=None,
        created_at=now,
        expires_at=now + timedelta(minutes=30),
    )
    plan = draft_plan.model_copy(update={"digest": plan_digest(draft_plan)}, deep=True)
    repo.put(plan)
    loaded = repo.get(plan.plan_id)
    if loaded is None or loaded.digest != plan_digest(loaded):
        raise RuntimeError(f"Không xác minh được digest cho plan {plan.plan_id}.")
    return plan.public().model_dump(mode="json", exclude_unset=True)


def main() -> None:
    """Tạo độc lập 2 plan (preview chỉ đọc & apply thật) trong ai_context_db."""
    project_id = UUID(os.environ["US3_PROJECT_ID"])
    owner_id = str(UUID(os.environ["US3_OWNER_ID"]))
    todo_state_id = UUID(os.environ["US3_TODO_STATE_ID"])
    apply_title = os.environ.get("US3_AI_TITLE", "Viết kiểm thử phân quyền từ đề xuất AI")
    preview_title = os.environ.get("US3_AI_PREVIEW_TITLE", "Bản nháp đề xuất AI trước khi xác nhận")

    now = datetime.now(UTC)
    due_date = (now.date() + timedelta(days=14)).isoformat()

    sessions, engine = build_sessions(Settings())
    try:
        repo = PostgresChatPlanRepository(sessions)
        plans = {
            "preview": _build_and_store_plan(
                repo,
                project_id=project_id,
                owner_id=owner_id,
                todo_state_id=todo_state_id,
                action_id="preview-tests",
                title=preview_title,
                now=now,
                due_date=due_date,
            ),
            "apply": _build_and_store_plan(
                repo,
                project_id=project_id,
                owner_id=owner_id,
                todo_state_id=todo_state_id,
                action_id="create-tests",
                title=apply_title,
                now=now,
                due_date=due_date,
            ),
        }
    finally:
        engine.dispose()

    print(AI_PLAN_START_MARKER)
    print(json.dumps(plans, ensure_ascii=True))
    print(AI_PLAN_END_MARKER)


if __name__ == "__main__":
    main()
