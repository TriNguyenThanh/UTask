"""Kiểm tra đề xuất bất biến; không thực thi thay đổi nghiệp vụ."""

import asyncio
import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import ValidationError

from errors import ServiceError
from models.chat import (
    ACTIONS_ADAPTER,
    ActionSnapshot,
    AddCommentAction,
    CompleteSprintAction,
    CreateTaskAction,
    LocalActionReference,
    PlanSourceVersion,
    ProjectTarget,
    SprintTarget,
    StoredChatPlan,
    TaskTarget,
)
from models.security import Principal


class ChatPlanRepository(Protocol):
    def put(self, plan: StoredChatPlan) -> None: ...
    def get(self, plan_id: UUID) -> StoredChatPlan | None: ...


class ChatPlanGateway(Protocol):
    async def authorize(self, principal: Principal, project_id: UUID): ...
    async def fetch(self, domain: str, principal: Principal, project_id: UUID, **parameters): ...


def plan_error(code="PLAN_INVALID", status=422):
    messages = {
        "PLAN_INVALID": "Kế hoạch chưa đầy đủ hoặc có dữ liệu không hợp lệ. Vui lòng xem lại.",
        "PLAN_NOT_FOUND": "Không tìm thấy kế hoạch của bạn.",
        "PLAN_EXPIRED": "Kế hoạch đã hết hạn. Vui lòng tạo kế hoạch mới.",
        "PLAN_MISMATCH": "Nội dung kế hoạch không khớp. Vui lòng xem lại bản kế hoạch.",
        "VERSION_CONFLICT": "Dữ liệu đã thay đổi. Vui lòng tạo lại kế hoạch từ dữ liệu mới.",
        "TARGET_ACCESS_DENIED": "Bạn không có quyền thực hiện thao tác này.",
        "CONTEXT_STALE": "Dữ liệu đã quá cũ. Vui lòng đọc lại dữ liệu trước khi lập kế hoạch.",
    }
    return ServiceError(code, messages[code], status)


def plan_digest(plan: StoredChatPlan) -> str:
    payload = plan.model_dump(mode="json", exclude={"digest"}, exclude_unset=True)
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class ChatPlanService:
    def __init__(
        self,
        repository,
        gateway,
        ttl_seconds,
        max_context_age_seconds=300,
        *,
        max_context_calls=30,
        max_context_bytes=65536,
        max_actions=100,
        timeout_seconds=10,
    ):
        if (
            min(
                ttl_seconds,
                max_context_age_seconds,
                max_context_calls,
                max_context_bytes,
                max_actions,
                timeout_seconds,
            )
            <= 0
            or max_actions > 100
        ):
            raise ValueError("Thời hạn kế hoạch và dữ liệu phải dương.")
        self.repository = repository
        self.gateway = gateway
        self.ttl_seconds = ttl_seconds
        self.max_context_age_seconds = max_context_age_seconds
        self.max_context_calls = max_context_calls
        self.max_context_bytes = max_context_bytes
        self.max_actions = max_actions
        self.timeout_seconds = timeout_seconds

    async def create(self, actions, principal, project_id, parent_plan_id=None) -> StoredChatPlan:
        project_id = UUID(str(project_id))
        version = 1
        if parent_plan_id is not None:
            parent = await self.get(parent_plan_id, principal)
            if parent.project_id != project_id:
                raise plan_error()
            version = parent.version + 1
        try:
            actions = [
                action.model_copy(deep=True) for action in ACTIONS_ADAPTER.validate_python(actions)
            ]
        except ValidationError as exc:
            raise plan_error() from exc
        if not 1 <= len(actions) <= self.max_actions:
            raise plan_error()
        snapshots, source_versions = await self._validate(actions, principal, project_id)
        now = datetime.now(UTC)
        plan = StoredChatPlan(
            plan_id=uuid4(),
            owner=principal.user_id,
            project_id=project_id,
            version=version,
            digest="0" * 64,
            actions=tuple(actions),
            snapshots=tuple(snapshots),
            source_versions=tuple(source_versions),
            parent_plan_id=parent_plan_id,
            created_at=now,
            expires_at=now + timedelta(seconds=self.ttl_seconds),
        )
        plan = plan.model_copy(update={"digest": plan_digest(plan)}, deep=True)
        self.repository.put(plan)
        return plan.model_copy(deep=True)

    async def get(self, plan_id, principal) -> StoredChatPlan:
        plan = self.repository.get(UUID(str(plan_id)))
        if plan is None or plan.owner != principal.user_id:
            raise plan_error("PLAN_NOT_FOUND", 404)
        await self.gateway.authorize(principal, plan.project_id)
        if plan.expires_at <= datetime.now(UTC):
            raise plan_error("PLAN_EXPIRED", 409)
        if not hmac.compare_digest(plan.digest, plan_digest(plan)):
            raise plan_error("PLAN_MISMATCH", 409)
        return plan.model_copy(deep=True)

    async def verify(self, plan_id, version, digest, principal) -> StoredChatPlan:
        plan = await self.get(plan_id, principal)
        if (
            type(version) is not int
            or version != plan.version
            or not hmac.compare_digest(plan.digest, digest)
        ):
            raise plan_error("PLAN_MISMATCH", 409)
        _, sources = await self._validate(list(plan.actions), principal, plan.project_id)
        if sources != list(plan.source_versions):
            raise plan_error("VERSION_CONFLICT", 409)
        return plan

    async def _validate(self, actions, principal, project_id):
        try:
            async with asyncio.timeout(self.timeout_seconds):
                return await self._validate_bounded(actions, principal, project_id)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ServiceError(
                "CONTEXT_INVALID", "Chưa xác minh được dữ liệu cần thiết để kiểm tra kế hoạch.", 502
            ) from exc
        except TimeoutError as exc:
            raise ServiceError(
                "WORKFLOW_TIMEOUT",
                "Quá thời gian kiểm tra kế hoạch. Vui lòng gửi lại yêu cầu.",
                504,
            ) from exc

    async def _validate_bounded(self, actions, principal, project_id):
        await self.gateway.authorize(principal, project_id)
        cache = {}
        source_versions = []
        snapshots = []
        simulated = {}
        previous_actions = {}
        consumed_calls = 0
        consumed_bytes = 0
        all_sprints = None

        def budget_error():
            return ServiceError(
                "BUDGET_EXCEEDED",
                "Kế hoạch vượt giới hạn kiểm tra. Vui lòng chia thành kế hoạch nhỏ hơn.",
                422,
            )

        async def fetch(domain, **parameters):
            nonlocal consumed_calls, consumed_bytes
            key = (domain, tuple(sorted((k, str(v)) for k, v in parameters.items())))
            if key not in cache:
                if consumed_calls >= self.max_context_calls:
                    raise budget_error()
                consumed_calls += 1
                doc = await self.gateway.fetch(domain, principal, project_id, **parameters)
                size = len(json.dumps(doc.data, ensure_ascii=False, default=str).encode())
                consumed_bytes += size
                if consumed_bytes > self.max_context_bytes:
                    raise budget_error()
                age = (datetime.now(UTC) - doc.as_of).total_seconds()
                if doc.status != "available" or not 0 <= age <= self.max_context_age_seconds:
                    raise plan_error("CONTEXT_STALE", 409)
                if str(doc.data.get("project_id")) != str(project_id):
                    raise plan_error("TARGET_ACCESS_DENIED", 403)
                cache[key] = doc.data
            return cache[key]

        project = await fetch("project")
        if str(project.get("id")) != str(project_id) or type(project.get("version")) is not int:
            raise plan_error()
        source_versions.append(
            PlanSourceVersion(domain="project", id=project_id, version=project["version"])
        )
        permissions = await fetch("permissions")
        if str(permissions.get("actor_id")) != principal.user_id:
            raise plan_error("TARGET_ACCESS_DENIED", 403)
        team = await fetch("team")
        actor = next(
            (
                m
                for m in team.get("members", [])
                if str(m.get("user_id")) == principal.user_id and m.get("status") == "ACTIVE"
            ),
            None,
        )
        if actor is None or actor.get("role") not in {"LEADER", "MEMBER"}:
            raise plan_error("TARGET_ACCESS_DENIED", 403)
        leader = actor["role"] == "LEADER"
        by_id = {a.action_id: a for a in actions}
        if len(by_id) != len(actions):
            raise plan_error()
        visiting, visited = set(), set()

        def visit(action_id):
            if action_id in visiting or action_id not in by_id:
                raise plan_error()
            if action_id in visited:
                return
            visiting.add(action_id)
            for dependency in by_id[action_id].depends_on:
                visit(dependency)
            visiting.remove(action_id)
            visited.add(action_id)

        ordered = set()
        for action in actions:
            visit(action.action_id)
            if not set(action.depends_on) <= ordered:
                raise plan_error()
            ordered.add(action.action_id)

        async def reference(ref, action, expected):
            if isinstance(ref, LocalActionReference):
                source = by_id.get(ref.action_id)
                if (
                    source is None
                    or source.type != expected
                    or ref.action_id not in action.depends_on
                ):
                    raise plan_error()
                return None
            if isinstance(ref, ProjectTarget):
                if ref.project_id != project_id:
                    raise plan_error("TARGET_ACCESS_DENIED", 403)
                return None
            domain = "task" if isinstance(ref, TaskTarget) else "sprint"
            identifier = ref.task_id if isinstance(ref, TaskTarget) else ref.sprint_id
            data = await fetch(domain, **{domain + "_id": str(identifier)})
            if data.get("archived_at") or data.get("deleted_at"):
                raise plan_error()
            if str(data.get("id")) != str(identifier):
                raise plan_error()
            if type(data.get("version")) is not int or data["version"] != ref.version:
                raise plan_error("VERSION_CONFLICT", 409)
            source = PlanSourceVersion(domain=domain, id=identifier, version=ref.version)
            if source not in source_versions:
                source_versions.append(source)
            return data

        async def sprint_inventory():
            nonlocal all_sprints
            if all_sprints is not None:
                return all_sprints
            rows, page, expected_total = [], 1, None
            while True:
                data = await fetch("sprints", page=page, page_size=50)
                total, items = data.get("total"), data.get("items")
                if type(total) is not int or not 0 <= total <= self.max_actions:
                    raise budget_error()
                if expected_total is not None and expected_total != total:
                    raise plan_error("VERSION_CONFLICT", 409)
                expected_total = total
                if not isinstance(items, list) or not items and data.get("has_more"):
                    raise plan_error()
                if data.get("page") != page or len(items) > 50:
                    raise plan_error()
                for row in items:
                    if str(row.get("project_id")) != str(project_id):
                        raise plan_error("TARGET_ACCESS_DENIED", 403)
                    source = PlanSourceVersion(
                        domain="sprint", id=row["id"], version=row["version"]
                    )
                    if source not in source_versions:
                        source_versions.append(source)
                rows.extend(items)
                if len(rows) > total:
                    raise plan_error()
                if data.get("has_more") is False:
                    if len(rows) != total or len({row["id"] for row in rows}) != total:
                        raise plan_error()
                    all_sprints = rows
                    return rows
                if data.get("has_more") is not True or len(rows) >= total:
                    raise plan_error()
                page += 1

        for action in actions:
            if permissions.get("actions", {}).get(action.type) is not True:
                raise plan_error("TARGET_ACCESS_DENIED", 403)
            current = None
            if hasattr(action, "target"):
                current = await reference(action.target, action, "create_task")
            target_key = None
            if current is not None:
                target_key = (action.target.kind, str(current["id"]))
                previous = previous_actions.get(target_key)
                if previous is not None and previous not in action.depends_on:
                    raise plan_error()
                current = simulated.get(target_key, current).copy()
                previous_actions[target_key] = action.action_id
            fields = getattr(action, "fields", None)
            if not leader:
                if action.type == "update_task":
                    if principal.user_id not in [str(x) for x in current.get("assignee_ids", [])]:
                        raise plan_error("TARGET_ACCESS_DENIED", 403)
                    if fields.model_fields_set - {
                        "title",
                        "description_html",
                        "acceptance_criteria",
                        "state_id",
                    }:
                        raise plan_error("TARGET_ACCESS_DENIED", 403)
                elif action.type != "add_comment":
                    raise plan_error("TARGET_ACCESS_DENIED", 403)
            if current and (current.get("archived_at") or current.get("deleted_at")):
                raise plan_error()
            if project.get("archived_at") or project.get("deleted_at"):
                raise plan_error()
            if isinstance(action, CreateTaskAction) and fields.state_id is None:
                default_id = project.get("default_state_id")
                defaults = [
                    state
                    for state in project.get("workflow_states", [])
                    if state.get("is_default") is True
                ]
                if (
                    not default_id
                    or len(defaults) != 1
                    or str(defaults[0].get("id")) != str(default_id)
                ):
                    raise plan_error()
                fields.state_id = UUID(str(default_id))
            if fields is not None:
                if (
                    getattr(fields, "scope_change_reason", None)
                    and "sprint" not in fields.model_fields_set
                ):
                    raise plan_error()
                if getattr(fields, "state_id", None):
                    project = await fetch("project")
                    if str(fields.state_id) not in {
                        str(s["id"]) for s in project.get("workflow_states", [])
                    }:
                        raise plan_error()
                for name, expected in (("parent", "create_task"), ("sprint", "create_sprint")):
                    ref = getattr(fields, name, None)
                    if ref is not None:
                        linked = await reference(ref, action, expected)
                        if (
                            name == "sprint"
                            and linked is None
                            and current
                            and current.get("sprint_id")
                            and current.get("sprint_id") != {"action_id": ref.action_id}
                        ):
                            raise plan_error()
                        if name == "sprint" and linked is not None:
                            linked = simulated.get(("sprint", str(linked["id"])), linked)
                            if linked.get("status") not in {"DRAFT", "ACTIVE"}:
                                raise plan_error()
                            if linked.get("archived_at"):
                                raise plan_error()
                            if (
                                linked.get("status") == "ACTIVE"
                                and not (fields.scope_change_reason or "").strip()
                            ):
                                raise plan_error()
                            if current and current.get("sprint_id") not in (
                                None,
                                str(linked["id"]),
                            ):
                                raise plan_error()
                if "sprint" in fields.model_fields_set and current and fields.sprint is None:
                    previous_sprint = current.get("sprint_id")
                    if previous_sprint and not isinstance(previous_sprint, dict):
                        source = await fetch("sprint", sprint_id=str(previous_sprint))
                        source = simulated.get(("sprint", str(source["id"])), source)
                        if source.get("status") not in {"DRAFT", "ACTIVE"}:
                            raise plan_error()
                        source_version = PlanSourceVersion(
                            domain="sprint", id=source["id"], version=source["version"]
                        )
                        if source_version not in source_versions:
                            source_versions.append(source_version)
                        if (
                            source.get("status") == "ACTIVE"
                            and not (fields.scope_change_reason or "").strip()
                        ):
                            raise plan_error()
                members = getattr(fields, "assignee_ids", None) or []
            else:
                members = []
            if isinstance(action, AddCommentAction):
                members = action.mentioned_user_ids
            if members:
                team = await fetch("team")
                active = {
                    str(m["user_id"])
                    for m in team.get("members", [])
                    if m.get("status") == "ACTIVE"
                }
                if any(str(member) not in active for member in members):
                    raise plan_error()
            if current is not None and isinstance(action.target, SprintTarget):
                if action.type in {"update_sprint", "start_sprint", "complete_sprint"}:
                    if current.get("status") == "COMPLETED":
                        raise plan_error()
                if action.type == "start_sprint" and (
                    current.get("status") != "DRAFT"
                    or not current.get("start_date")
                    or not current.get("end_date")
                ):
                    raise plan_error()
                if action.type == "start_sprint":
                    inventory = await sprint_inventory()
                    if any(
                        simulated.get(("sprint", str(row["id"])), row).get("status") == "ACTIVE"
                        and str(row["id"]) != str(current["id"])
                        for row in inventory
                    ):
                        raise plan_error()
                if action.type == "complete_sprint" and current.get("status") != "ACTIVE":
                    raise plan_error()
                if fields is not None:
                    values = fields.model_dump(exclude_unset=True)
                    start = values.get("start_date", current.get("start_date"))
                    end = values.get("end_date", current.get("end_date"))
                    if start and end and str(start) > str(end):
                        raise plan_error()
                    if current.get("status") == "ACTIVE" and (not start or not end):
                        raise plan_error()
            if isinstance(action, CompleteSprintAction) and action.target_sprint is not None:
                destination = await reference(action.target_sprint, action, "create_sprint")
                if destination:
                    destination = simulated.get(("sprint", str(destination["id"])), destination)
                if destination and (
                    destination.get("status") != "DRAFT"
                    or destination["id"] == str(action.target.sprint_id)
                ):
                    raise plan_error()
            if fields is not None:
                changes = fields.model_dump(
                    mode="json", exclude_unset=not action.type.startswith("create_")
                )
            elif action.type == "start_sprint":
                changes = {"status": "ACTIVE"}
            elif action.type == "complete_sprint":
                changes = {
                    "status": "COMPLETED",
                    "unfinished_tasks": action.unfinished_tasks,
                    "target_sprint": action.target_sprint.model_dump(mode="json")
                    if action.target_sprint
                    else None,
                }
            else:
                changes = {
                    "content_html": action.content_html,
                    "mentioned_user_ids": [str(x) for x in action.mentioned_user_ids],
                }
            before = {name: current.get(name) for name in changes} if current else {}
            if current and "sprint" in changes:
                before["sprint"] = current.get("sprint_id")
            after = {**before, **changes}
            snapshots.append(ActionSnapshot(action_id=action.action_id, before=before, after=after))
            if target_key is not None and action.type != "add_comment":
                simulated[target_key] = {**current, **changes}
                if "sprint" in changes:
                    ref = getattr(fields, "sprint", None)
                    simulated[target_key]["sprint_id"] = (
                        str(ref.sprint_id)
                        if isinstance(ref, SprintTarget)
                        else (
                            {"action_id": ref.action_id}
                            if isinstance(ref, LocalActionReference)
                            else None
                        )
                    )
        if (
            len(
                json.dumps(
                    [s.model_dump(mode="json") for s in snapshots], ensure_ascii=False
                ).encode()
            )
            > self.max_context_bytes
        ):
            raise budget_error()
        return snapshots, source_versions
