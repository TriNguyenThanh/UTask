"""Kiểm tra đề xuất bất biến; không thực thi thay đổi nghiệp vụ."""

import asyncio
import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import ValidationError

from errors import ServiceError, plan_invalid_message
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
from models.logging_context import log_event, validation_locs
from models.security import Principal

logger = logging.getLogger(__name__)


class ChatPlanRepository(Protocol):
    def put(self, plan: StoredChatPlan) -> None: ...
    def get(self, plan_id: UUID) -> StoredChatPlan | None: ...


class ChatPlanGateway(Protocol):
    async def authorize(self, principal: Principal, project_id: UUID): ...
    async def fetch(self, domain: str, principal: Principal, project_id: UUID, **parameters): ...


def plan_error(code="PLAN_INVALID", status=422, *, message: str | None = None):
    messages = {
        "PLAN_INVALID": plan_invalid_message(),
        "PLAN_NOT_FOUND": "Không tìm thấy kế hoạch của bạn.",
        "PLAN_EXPIRED": "Kế hoạch đã hết hạn. Vui lòng tạo kế hoạch mới.",
        "PLAN_MISMATCH": "Nội dung kế hoạch không khớp. Vui lòng xem lại bản kế hoạch.",
        "VERSION_CONFLICT": "Dữ liệu đã thay đổi. Vui lòng tạo lại kế hoạch từ dữ liệu mới.",
        "TARGET_ACCESS_DENIED": "Bạn không có quyền thực hiện thao tác này.",
        "CONTEXT_STALE": "Dữ liệu đã quá cũ. Vui lòng đọc lại dữ liệu trước khi lập kế hoạch.",
    }
    return ServiceError(code, message or messages[code], status)


def _reject_plan(
    code: str = "PLAN_INVALID",
    status: int = 422,
    *,
    reason: str,
    **fields: object,
) -> ServiceError:
    log_event(
        logger,
        logging.WARNING,
        "chat_plan_rejected",
        error_code=code,
        status_code=status,
        reason=reason,
        **fields,
    )
    return plan_error(
        code,
        status,
        message=plan_invalid_message(reason) if code == "PLAN_INVALID" else None,
    )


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
                raise _reject_plan(
                    reason="parent_project_mismatch",
                    project_id=project_id,
                    parent_plan_id=parent_plan_id,
                )
            version = parent.version + 1
        try:
            actions = [
                action.model_copy(deep=True) for action in ACTIONS_ADAPTER.validate_python(actions)
            ]
        except ValidationError as exc:
            raise _reject_plan(
                reason="actions_schema_invalid",
                project_id=project_id,
                parent_plan_id=parent_plan_id,
                fields=validation_locs(exc.errors()),
            ) from exc
        if not 1 <= len(actions) <= self.max_actions:
            raise _reject_plan(
                reason="actions_count_out_of_range",
                project_id=project_id,
                parent_plan_id=parent_plan_id,
                action_count=len(actions),
            )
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
        log_event(
            logger,
            logging.INFO,
            "chat_plan_created",
            plan_id=plan.plan_id,
            parent_plan_id=parent_plan_id,
            project_id=project_id,
            version=plan.version,
            action_count=len(actions),
            action_types=[action.type for action in actions],
        )
        return plan.model_copy(deep=True)

    async def get(self, plan_id, principal) -> StoredChatPlan:
        plan = self.repository.get(UUID(str(plan_id)))
        if plan is None or plan.owner != principal.user_id:
            raise _reject_plan(
                "PLAN_NOT_FOUND", 404, reason="plan_not_found_or_not_owner", plan_id=plan_id
            )
        await self.gateway.authorize(principal, plan.project_id)
        if plan.expires_at <= datetime.now(UTC):
            raise _reject_plan(
                "PLAN_EXPIRED",
                409,
                reason="plan_expired",
                plan_id=plan.plan_id,
                project_id=plan.project_id,
            )
        if not hmac.compare_digest(plan.digest, plan_digest(plan)):
            raise _reject_plan(
                "PLAN_MISMATCH",
                409,
                reason="digest_mismatch",
                plan_id=plan.plan_id,
                project_id=plan.project_id,
            )
        return plan.model_copy(deep=True)

    async def verify(self, plan_id, version, digest, principal) -> StoredChatPlan:
        plan = await self.get(plan_id, principal)
        if (
            type(version) is not int
            or version != plan.version
            or not hmac.compare_digest(plan.digest, digest)
        ):
            raise _reject_plan(
                "PLAN_MISMATCH",
                409,
                reason="version_or_digest_mismatch",
                plan_id=plan.plan_id,
                project_id=plan.project_id,
                version=plan.version,
            )
        _, sources = await self._validate(list(plan.actions), principal, plan.project_id)
        if sources != list(plan.source_versions):
            raise _reject_plan(
                "VERSION_CONFLICT",
                409,
                reason="source_versions_changed",
                plan_id=plan.plan_id,
                project_id=plan.project_id,
                version=plan.version,
            )
        log_event(
            logger,
            logging.INFO,
            "chat_plan_verified",
            plan_id=plan.plan_id,
            project_id=plan.project_id,
            version=plan.version,
        )
        return plan

    async def _validate(self, actions, principal, project_id):
        try:
            async with asyncio.timeout(self.timeout_seconds):
                return await self._validate_bounded(actions, principal, project_id)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            log_event(
                logger,
                logging.WARNING,
                "chat_plan_context_invalid",
                project_id=project_id,
                error_code="CONTEXT_INVALID",
                exc_type=type(exc).__name__,
                action_count=len(actions),
            )
            raise ServiceError(
                "CONTEXT_INVALID", "Chưa xác minh được dữ liệu cần thiết để kiểm tra kế hoạch.", 502
            ) from exc
        except TimeoutError as exc:
            log_event(
                logger,
                logging.WARNING,
                "chat_plan_validation_timeout",
                project_id=project_id,
                error_code="WORKFLOW_TIMEOUT",
                action_count=len(actions),
            )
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
                    log_event(
                        logger,
                        logging.WARNING,
                        "chat_plan_budget_exceeded",
                        project_id=project_id,
                        error_code="BUDGET_EXCEEDED",
                        budget_kind="context_calls",
                        domain=domain,
                    )
                    raise budget_error()
                consumed_calls += 1
                doc = await self.gateway.fetch(domain, principal, project_id, **parameters)
                size = len(json.dumps(doc.data, ensure_ascii=False, default=str).encode())
                consumed_bytes += size
                if consumed_bytes > self.max_context_bytes:
                    log_event(
                        logger,
                        logging.WARNING,
                        "chat_plan_budget_exceeded",
                        project_id=project_id,
                        error_code="BUDGET_EXCEEDED",
                        budget_kind="context_bytes",
                        domain=domain,
                        payload_bytes=consumed_bytes,
                    )
                    raise budget_error()
                age = (datetime.now(UTC) - doc.as_of).total_seconds()
                if (
                    doc.status not in {"available", "partial"}
                    or not 0 <= age <= self.max_context_age_seconds
                ):
                    raise _reject_plan(
                        "CONTEXT_STALE",
                        409,
                        reason="context_stale_or_unavailable",
                        project_id=project_id,
                        domain=domain,
                        context_status=doc.status,
                    )
                if domain != "sprints" and doc.data.get("has_more") is True:
                    raise _reject_plan(
                        reason="context_incomplete",
                        project_id=project_id,
                        domain=domain,
                        context_status=doc.status,
                    )
                if str(doc.data.get("project_id")) != str(project_id):
                    raise _reject_plan(
                        "TARGET_ACCESS_DENIED",
                        403,
                        reason="context_project_mismatch",
                        project_id=project_id,
                        domain=domain,
                    )
                cache[key] = doc.data
            return cache[key]

        project = await fetch("project")
        if str(project.get("id")) != str(project_id) or type(project.get("version")) is not int:
            raise _reject_plan(reason="project_metadata_invalid", project_id=project_id)
        source_versions.append(
            PlanSourceVersion(domain="project", id=project_id, version=project["version"])
        )
        permissions = await fetch("permissions")
        if str(permissions.get("actor_id")) != principal.user_id:
            raise _reject_plan(
                "TARGET_ACCESS_DENIED",
                403,
                reason="permissions_actor_mismatch",
                project_id=project_id,
            )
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
            raise _reject_plan(
                "TARGET_ACCESS_DENIED",
                403,
                reason="actor_inactive_or_invalid_role",
                project_id=project_id,
            )
        leader = actor["role"] == "LEADER"
        by_id = {a.action_id: a for a in actions}
        if len(by_id) != len(actions):
            raise _reject_plan(
                reason="duplicate_action_id",
                project_id=project_id,
                action_count=len(actions),
            )
        visiting, visited = set(), set()

        def visit(action_id):
            if action_id in visiting or action_id not in by_id:
                raise _reject_plan(
                    reason="dependency_cycle_or_unknown",
                    project_id=project_id,
                    action_id=action_id,
                )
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
                raise _reject_plan(
                    reason="dependency_order_invalid",
                    project_id=project_id,
                    action_id=action.action_id,
                    action_type=action.type,
                )
            ordered.add(action.action_id)

        async def reference(ref, action, expected, field: str = "target"):
            if isinstance(ref, LocalActionReference):
                source = by_id.get(ref.action_id)
                if (
                    source is None
                    or source.type != expected
                    or ref.action_id not in action.depends_on
                ):
                    raise _reject_plan(
                        reason="local_reference_invalid",
                        project_id=project_id,
                        action_id=action.action_id,
                        action_type=action.type,
                        fields=[field],
                    )
                return None
            if isinstance(ref, ProjectTarget):
                if ref.project_id != project_id:
                    raise _reject_plan(
                        "TARGET_ACCESS_DENIED",
                        403,
                        reason="target_project_mismatch",
                        project_id=project_id,
                        action_id=action.action_id,
                        action_type=action.type,
                        fields=[field],
                    )
                return None
            domain = "task" if isinstance(ref, TaskTarget) else "sprint"
            identifier = ref.task_id if isinstance(ref, TaskTarget) else ref.sprint_id
            data = await fetch(domain, **{domain + "_id": str(identifier)})
            if data.get("archived_at") or data.get("deleted_at"):
                raise _reject_plan(
                    reason="target_archived_or_deleted",
                    project_id=project_id,
                    domain=domain,
                    action_id=action.action_id,
                    action_type=action.type,
                    fields=[field],
                )
            if str(data.get("id")) != str(identifier):
                raise _reject_plan(
                    reason="target_id_mismatch",
                    project_id=project_id,
                    domain=domain,
                    action_id=action.action_id,
                    action_type=action.type,
                    fields=[field],
                )
            if type(data.get("version")) is not int or data["version"] != ref.version:
                raise _reject_plan(
                    "VERSION_CONFLICT",
                    409,
                    reason="target_version_conflict",
                    project_id=project_id,
                    domain=domain,
                    action_id=action.action_id,
                    action_type=action.type,
                    fields=[field],
                )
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
                    log_event(
                        logger,
                        logging.WARNING,
                        "chat_plan_budget_exceeded",
                        project_id=project_id,
                        error_code="BUDGET_EXCEEDED",
                        budget_kind="sprint_inventory_total",
                    )
                    raise budget_error()
                if expected_total is not None and expected_total != total:
                    raise _reject_plan(
                        "VERSION_CONFLICT",
                        409,
                        reason="sprint_inventory_total_changed",
                        project_id=project_id,
                    )
                expected_total = total
                if not isinstance(items, list) or not items and data.get("has_more"):
                    raise _reject_plan(
                        reason="sprint_inventory_page_invalid", project_id=project_id
                    )
                if data.get("page") != page or len(items) > 50:
                    raise _reject_plan(
                        reason="sprint_inventory_page_mismatch", project_id=project_id
                    )
                for row in items:
                    if str(row.get("project_id")) != str(project_id):
                        raise _reject_plan(
                            "TARGET_ACCESS_DENIED",
                            403,
                            reason="sprint_inventory_project_mismatch",
                            project_id=project_id,
                        )
                    source = PlanSourceVersion(
                        domain="sprint", id=row["id"], version=row["version"]
                    )
                    if source not in source_versions:
                        source_versions.append(source)
                rows.extend(items)
                if len(rows) > total:
                    raise _reject_plan(reason="sprint_inventory_overflow", project_id=project_id)
                if data.get("has_more") is False:
                    if len(rows) != total or len({row["id"] for row in rows}) != total:
                        raise _reject_plan(
                            reason="sprint_inventory_incomplete", project_id=project_id
                        )
                    all_sprints = rows
                    return rows
                if data.get("has_more") is not True or len(rows) >= total:
                    raise _reject_plan(
                        reason="sprint_inventory_pagination_invalid", project_id=project_id
                    )
                page += 1

        for action_index, action in enumerate(actions):
            if permissions.get("actions", {}).get(action.type) is not True:
                raise _reject_plan(
                    "TARGET_ACCESS_DENIED",
                    403,
                    reason="action_permission_denied",
                    project_id=project_id,
                    action_index=action_index,
                    action_id=action.action_id,
                    action_type=action.type,
                )
            current = None
            if hasattr(action, "target"):
                current = await reference(action.target, action, "create_task")
            target_key = None
            if current is not None:
                target_key = (action.target.kind, str(current["id"]))
                previous = previous_actions.get(target_key)
                if previous is not None and previous not in action.depends_on:
                    raise _reject_plan(
                        reason="same_target_requires_dependency",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                    )
                current = simulated.get(target_key, current).copy()
                previous_actions[target_key] = action.action_id
            fields = getattr(action, "fields", None)
            if not leader:
                if action.type == "update_task":
                    if principal.user_id not in [str(x) for x in current.get("assignee_ids", [])]:
                        raise _reject_plan(
                            "TARGET_ACCESS_DENIED",
                            403,
                            reason="member_update_unassigned",
                            project_id=project_id,
                            action_index=action_index,
                            action_id=action.action_id,
                            action_type=action.type,
                        )
                    forbidden = fields.model_fields_set - {
                        "title",
                        "description_html",
                        "acceptance_criteria",
                        "state_id",
                    }
                    if forbidden:
                        raise _reject_plan(
                            "TARGET_ACCESS_DENIED",
                            403,
                            reason="member_update_forbidden_fields",
                            project_id=project_id,
                            action_index=action_index,
                            action_id=action.action_id,
                            action_type=action.type,
                            fields=sorted(forbidden),
                        )
                elif action.type != "add_comment":
                    raise _reject_plan(
                        "TARGET_ACCESS_DENIED",
                        403,
                        reason="member_action_forbidden",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                    )
            if current and (current.get("archived_at") or current.get("deleted_at")):
                raise _reject_plan(
                    reason="target_archived_or_deleted",
                    project_id=project_id,
                    action_index=action_index,
                    action_id=action.action_id,
                    action_type=action.type,
                )
            if project.get("archived_at") or project.get("deleted_at"):
                raise _reject_plan(
                    reason="project_archived_or_deleted",
                    project_id=project_id,
                    action_index=action_index,
                    action_id=action.action_id,
                    action_type=action.type,
                )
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
                    raise _reject_plan(
                        reason="default_state_unavailable",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                        fields=["state_id"],
                    )
                fields.state_id = UUID(str(default_id))
            if fields is not None:
                if (
                    getattr(fields, "scope_change_reason", None)
                    and "sprint" not in fields.model_fields_set
                ):
                    raise _reject_plan(
                        reason="scope_change_reason_without_sprint",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                        fields=["scope_change_reason"],
                    )
                if getattr(fields, "state_id", None):
                    project = await fetch("project")
                    if str(fields.state_id) not in {
                        str(s["id"]) for s in project.get("workflow_states", [])
                    }:
                        raise _reject_plan(
                            reason="invalid_workflow_state",
                            project_id=project_id,
                            action_index=action_index,
                            action_id=action.action_id,
                            action_type=action.type,
                            fields=["state_id"],
                        )
                for name, expected in (("parent", "create_task"), ("sprint", "create_sprint")):
                    ref = getattr(fields, name, None)
                    if ref is not None:
                        linked = await reference(ref, action, expected, field=name)
                        if (
                            name == "sprint"
                            and linked is None
                            and current
                            and current.get("sprint_id")
                            and current.get("sprint_id") != {"action_id": ref.action_id}
                        ):
                            raise _reject_plan(
                                reason="sprint_switch_missing_clear_dependency",
                                project_id=project_id,
                                action_index=action_index,
                                action_id=action.action_id,
                                action_type=action.type,
                                fields=["sprint"],
                            )
                        if name == "sprint" and linked is not None:
                            linked = simulated.get(("sprint", str(linked["id"])), linked)
                            if linked.get("status") not in {"DRAFT", "ACTIVE"}:
                                raise _reject_plan(
                                    reason="sprint_status_not_editable",
                                    project_id=project_id,
                                    action_index=action_index,
                                    action_id=action.action_id,
                                    action_type=action.type,
                                    fields=["sprint"],
                                )
                            if linked.get("archived_at"):
                                raise _reject_plan(
                                    reason="sprint_archived",
                                    project_id=project_id,
                                    action_index=action_index,
                                    action_id=action.action_id,
                                    action_type=action.type,
                                    fields=["sprint"],
                                )
                            if (
                                linked.get("status") == "ACTIVE"
                                and not (fields.scope_change_reason or "").strip()
                            ):
                                raise _reject_plan(
                                    reason="active_sprint_missing_scope_change_reason",
                                    project_id=project_id,
                                    action_index=action_index,
                                    action_id=action.action_id,
                                    action_type=action.type,
                                    fields=["scope_change_reason"],
                                )
                            if current and current.get("sprint_id") not in (
                                None,
                                str(linked["id"]),
                            ):
                                raise _reject_plan(
                                    reason="direct_sprint_transfer_not_allowed",
                                    project_id=project_id,
                                    action_index=action_index,
                                    action_id=action.action_id,
                                    action_type=action.type,
                                    fields=["sprint"],
                                )
                if "sprint" in fields.model_fields_set and current and fields.sprint is None:
                    previous_sprint = current.get("sprint_id")
                    if previous_sprint and not isinstance(previous_sprint, dict):
                        source = await fetch("sprint", sprint_id=str(previous_sprint))
                        source = simulated.get(("sprint", str(source["id"])), source)
                        if source.get("status") not in {"DRAFT", "ACTIVE"}:
                            raise _reject_plan(
                                reason="clear_completed_sprint_not_allowed",
                                project_id=project_id,
                                action_index=action_index,
                                action_id=action.action_id,
                                action_type=action.type,
                                fields=["sprint"],
                            )
                        source_version = PlanSourceVersion(
                            domain="sprint", id=source["id"], version=source["version"]
                        )
                        if source_version not in source_versions:
                            source_versions.append(source_version)
                        if (
                            source.get("status") == "ACTIVE"
                            and not (fields.scope_change_reason or "").strip()
                        ):
                            raise _reject_plan(
                                reason="clear_active_sprint_missing_scope_change_reason",
                                project_id=project_id,
                                action_index=action_index,
                                action_id=action.action_id,
                                action_type=action.type,
                                fields=["scope_change_reason"],
                            )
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
                    raise _reject_plan(
                        reason="inactive_or_unknown_member",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                        fields=[
                            "mentioned_user_ids"
                            if isinstance(action, AddCommentAction)
                            else "assignee_ids"
                        ],
                    )
            if current is not None and isinstance(action.target, SprintTarget):
                if action.type in {"update_sprint", "start_sprint", "complete_sprint"}:
                    if current.get("status") == "COMPLETED":
                        raise _reject_plan(
                            reason="completed_sprint_immutable",
                            project_id=project_id,
                            action_index=action_index,
                            action_id=action.action_id,
                            action_type=action.type,
                        )
                if action.type == "start_sprint" and (
                    current.get("status") != "DRAFT"
                    or not current.get("start_date")
                    or not current.get("end_date")
                ):
                    raise _reject_plan(
                        reason="start_sprint_requires_draft_and_dates",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                    )
                if action.type == "start_sprint":
                    inventory = await sprint_inventory()
                    if any(
                        simulated.get(("sprint", str(row["id"])), row).get("status") == "ACTIVE"
                        and str(row["id"]) != str(current["id"])
                        for row in inventory
                    ):
                        raise _reject_plan(
                            reason="start_sprint_conflicts_with_active_sprint",
                            project_id=project_id,
                            action_index=action_index,
                            action_id=action.action_id,
                            action_type=action.type,
                        )
                if action.type == "complete_sprint" and current.get("status") != "ACTIVE":
                    raise _reject_plan(
                        reason="complete_sprint_requires_active_status",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                    )
                if fields is not None:
                    values = fields.model_dump(exclude_unset=True)
                    start = values.get("start_date", current.get("start_date"))
                    end = values.get("end_date", current.get("end_date"))
                    if start and end and str(start) > str(end):
                        raise _reject_plan(
                            reason="sprint_date_range_invalid",
                            project_id=project_id,
                            action_index=action_index,
                            action_id=action.action_id,
                            action_type=action.type,
                            fields=["start_date", "end_date"],
                        )
                    if current.get("status") == "ACTIVE" and (not start or not end):
                        raise _reject_plan(
                            reason="active_sprint_requires_dates",
                            project_id=project_id,
                            action_index=action_index,
                            action_id=action.action_id,
                            action_type=action.type,
                            fields=["start_date", "end_date"],
                        )
            if isinstance(action, CompleteSprintAction) and action.target_sprint is not None:
                destination = await reference(
                    action.target_sprint, action, "create_sprint", field="target_sprint"
                )
                if destination:
                    destination = simulated.get(("sprint", str(destination["id"])), destination)
                if destination and (
                    destination.get("status") != "DRAFT"
                    or destination["id"] == str(action.target.sprint_id)
                ):
                    raise _reject_plan(
                        reason="complete_sprint_target_invalid",
                        project_id=project_id,
                        action_index=action_index,
                        action_id=action.action_id,
                        action_type=action.type,
                        fields=["target_sprint"],
                    )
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
