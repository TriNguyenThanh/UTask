"""Project-bound domain tools; model input never selects endpoints or credentials."""

import asyncio
import hashlib
import json
import logging
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from pydantic import ValidationError

from errors import CONTEXT_REJECTION_NOTE, ServiceError, failure
from models.chat_context import ChatContextDocument, ChatPagination, ChatTaskSearch
from models.logging_context import log_event
from models.security import Principal

logger = logging.getLogger(__name__)


class ChatContextToolPool:
    def __init__(
        self,
        gateway,
        principal: Principal,
        project_id: UUID,
        max_calls: int,
        github_enabled: bool = False,
    ):
        if max_calls < 0:
            raise ValueError("max_calls must be nonnegative")
        self.gateway = gateway
        self.principal = principal
        self.project_id = UUID(str(project_id))
        self.max_calls = max_calls
        self.github_enabled = github_enabled
        self.documents: dict[str, ChatContextDocument] = {}
        self.calls = 0
        self._bytes = 0

    async def _fetch(self, domain: str, **parameters) -> dict:
        if self.calls >= self.max_calls:
            log_event(
                logger,
                logging.WARNING,
                "chat_context_budget_exceeded",
                project_id=self.project_id,
                domain=domain,
                error_code="BUDGET_EXCEEDED",
                tool_calls=self.calls,
            )
            raise failure("BUDGET_EXCEEDED")
        self.calls += 1
        started = monotonic()
        context_status = None
        error_code = None
        retryable = False
        payload_bytes = None
        try:
            if domain == "github_activity" and not self.github_enabled:
                raise failure("CONTEXT_INVALID")
            settings = getattr(self.gateway, "settings", None)
            try:
                async with asyncio.timeout(getattr(settings, "http_timeout_seconds", 3)):
                    await self.gateway.authorize(self.principal, self.project_id)
                    document = await self.gateway.fetch(
                        domain, self.principal, self.project_id, **parameters
                    )
                document = ChatContextDocument.model_validate(document)
            except TimeoutError as exc:
                rejected = CONTEXT_REJECTION_NOTE in getattr(exc.__cause__, "__notes__", ())
                raise failure("CONTEXT_UNAVAILABLE", retryable=not rejected) from exc
            except (ValidationError, TypeError, ValueError) as exc:
                raise failure("CONTEXT_INVALID") from exc
            self._validate_document(document, domain, parameters, settings)
            context_status = document.status
            payload = document.model_dump(mode="json")
            size = len(json.dumps(payload, ensure_ascii=False).encode())
            payload_bytes = size
            if self._bytes + size > getattr(settings, "max_context_bytes", 65_536):
                raise failure("BUDGET_EXCEEDED")
            self._bytes += size
            identifier = parameters.get("task_id") or parameters.get("sprint_id")
            if domain in {"tasks", "sprints", "comments"}:
                identifier = hashlib.sha256(
                    json.dumps(parameters, sort_keys=True).encode()
                ).hexdigest()
            self.documents[f"{domain}:{identifier or self.project_id}"] = document.model_copy(
                deep=True
            )
            return payload
        except ServiceError as error:
            error_code = error.code
            retryable = error.retryable
            raise
        finally:
            log_event(
                logger,
                logging.WARNING if error_code else logging.INFO,
                "chat_context_fetch",
                project_id=self.project_id,
                domain=domain,
                context_status=context_status,
                error_code=error_code,
                retryable=retryable,
                tool_calls=self.calls,
                payload_bytes=payload_bytes,
                duration_ms=round((monotonic() - started) * 1000, 2),
            )

    def _validate_document(
        self, document: ChatContextDocument, domain: str, parameters: dict, settings
    ) -> None:
        if document.domain != domain or document.data.get("project_id") != str(self.project_id):
            raise failure("CONTEXT_INVALID")
        expected_id = None
        if domain in {"task", "sprint"}:
            expected_id = parameters.get(domain + "_id")
        if expected_id is not None and document.data.get("id") != str(expected_id):
            raise failure("CONTEXT_INVALID")
        if domain == "permissions" and document.data.get("actor_id") != self.principal.user_id:
            raise failure("CONTEXT_INVALID")
        age = (datetime.now(UTC) - document.as_of).total_seconds()
        max_age = getattr(settings, "context_max_age_seconds", 300)
        if document.status == "stale" or age > max_age:
            raise failure("CONTEXT_STALE")
        if age < -5:
            raise failure("CONTEXT_INVALID")
        if document.status in {"missing", "unavailable"}:
            raise failure("CONTEXT_UNAVAILABLE")

    async def get_project_context(self) -> dict:
        """Đọc thông tin cơ bản và danh sách trạng thái công việc hợp lệ của dự án."""
        return await self._fetch("project")

    async def search_tasks(
        self,
        search: str = "",
        state_id: str | None = None,
        assignee_id: str | None = None,
        sprint_id: str | None = None,
        priority: str | None = None,
        is_blocked: bool | None = None,
        due_date_from: str | None = None,
        due_date_to: str | None = None,
        include_details: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """Tìm hoặc liệt kê công việc trong dự án; mặc định trả bản gọn (không gồm mô tả dài).

        Dùng include_details=False (tối đa page_size=50) khi thống kê hoặc liệt kê danh sách
        UTASK-*; bật include_details=True hoặc gọi get_task_context(task_id) khi cần đọc
        description, acceptance_criteria và dependencies. Luôn kiểm tra has_more để đọc tiếp trang.
        """
        try:
            parameters = ChatTaskSearch(
                search=search,
                state_id=state_id,
                assignee_id=assignee_id,
                sprint_id=sprint_id,
                priority=priority,
                is_blocked=is_blocked,
                due_date_from=due_date_from,
                due_date_to=due_date_to,
                include_details=include_details,
                page=page,
                page_size=page_size,
            ).model_dump(exclude_none=True)
        except (ValidationError, ValueError) as exc:
            raise failure("CONTEXT_INVALID") from exc
        return await self._fetch("tasks", **parameters)

    async def get_task_context(self, task_id: str) -> dict:
        """Đọc chi tiết một công việc (bao gồm mô tả, tiêu chí, phụ thuộc) thuộc dự án."""
        return await self._fetch("task", task_id=task_id)

    async def get_team_context(self) -> dict:
        """Đọc thành viên, năng lực (giờ/tuần), khối lượng còn lại (điểm) và thống kê task.

        Mỗi thành viên có sẵn bộ đếm: assigned_task_count, completed_task_count,
        in_progress_task_count, unstarted_task_count, blocked_task_count, overdue_task_count.
        """
        return await self._fetch("team")

    async def get_progress_context(self, sprint_id: str | None = None) -> dict:
        """Đọc số liệu tiến độ của dự án hoặc một chu kỳ làm việc."""
        return await self._fetch(
            "progress", **({"sprint_id": sprint_id} if sprint_id is not None else {})
        )

    async def get_development_context(self) -> dict:
        """Đọc hoạt động GitHub khi được cấu hình cho phép."""
        return await self._fetch("github_activity")

    async def list_sprints(self, page: int = 1, page_size: int = 20) -> dict:
        """Liệt kê chu kỳ làm việc có phân trang trong dự án."""
        try:
            pagination = ChatPagination(page=page, page_size=page_size).model_dump()
        except ValidationError as exc:
            raise failure("CONTEXT_INVALID") from exc
        return await self._fetch("sprints", **pagination)

    async def get_sprint_context(self, sprint_id: str) -> dict:
        """Đọc phiên bản, mục tiêu và phạm vi một chu kỳ làm việc."""
        return await self._fetch("sprint", sprint_id=sprint_id)

    async def get_comments_context(self, task_id: str, page: int = 1, page_size: int = 20) -> dict:
        """Đọc bình luận của công việc trong dự án, có phân trang."""
        try:
            pagination = ChatPagination(page=page, page_size=page_size).model_dump()
        except ValidationError as exc:
            raise failure("CONTEXT_INVALID") from exc
        return await self._fetch("comments", task_id=task_id, **pagination)

    async def get_action_permissions(self) -> dict:
        """Đọc quyền hiện hành theo thao tác; không cấp quyền ghi cho AI."""
        return await self._fetch("permissions")

    def tools(self) -> list:
        tools = [
            self.get_project_context,
            self.search_tasks,
            self.get_task_context,
            self.get_team_context,
            self.get_progress_context,
            self.list_sprints,
            self.get_sprint_context,
            self.get_comments_context,
            self.get_action_permissions,
        ]
        if self.github_enabled:
            tools.append(self.get_development_context)
        return tools

    def snapshot(self) -> dict[str, ChatContextDocument]:
        return {key: value.model_copy(deep=True) for key, value in self.documents.items()}
