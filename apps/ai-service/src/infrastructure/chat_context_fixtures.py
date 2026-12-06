"""Explicit local chat fixture adapter; never substitutes for an unavailable owner API."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from config import Settings
from errors import failure
from models.chat_context import ChatContextDocument, ChatPagination, ChatTaskSearch
from models.security import Principal

CHAT_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "chat.json"


class MockChatContextAdapter:
    def __init__(self, settings: Settings, fixture_path: Path | None = None):
        if not settings.mock_test or settings.environment not in {"development", "test"}:
            raise ValueError("Chat fixtures require MOCK_TEST in development/test")
        self.settings = settings
        resolved = fixture_path or (
            settings.mock_data_dir / "chat.json" if settings.mock_data_dir else CHAT_FIXTURE_PATH
        )
        self.dataset = json.loads(resolved.read_text(encoding="utf-8"))
        # Each read materializes a current synthetic snapshot. Historical event
        # dates stay in the fixture; a long-lived demo adapter must not expire.
        self._now = lambda: datetime.now(UTC)
        self._validate_references()

    def _validate_references(self) -> None:
        dataset = self.dataset
        project_id = dataset["project"]["id"]
        states = {row["id"]: row for row in dataset["project"]["workflow_states"]}
        members = {row["user_id"] for row in dataset["members"]}
        tasks = {row["id"]: row for row in dataset["tasks"]}
        sprints = {row["id"]: row for row in dataset["sprints"]}
        for identifier in [project_id, *states, *members, *tasks, *sprints]:
            if str(UUID(identifier)) != identifier:
                raise ValueError("Fixture identifiers must be canonical UUIDs")
        for task in tasks.values():
            if (
                task["state_id"] not in states
                or not set(task["assignee_ids"]) <= members
                or not set(task["dependencies"]) <= tasks.keys()
                or task["status"] != states[task["state_id"]]["group"]
                or task["version"] < 1
                or task["sprint_id"] not in {None, *sprints}
            ):
                raise ValueError("Incoherent task fixture")
        for sprint in sprints.values():
            expected = {key for key, task in tasks.items() if task["sprint_id"] == sprint["id"]}
            if set(sprint["task_ids"]) != expected or sprint["version"] < 1:
                raise ValueError("Incoherent sprint fixture")
        for comment in dataset["comments"]:
            if (
                comment["task_id"] not in tasks
                or comment["user_id"] not in members
                or not set(comment["mention_ids"]) <= members
            ):
                raise ValueError("Incoherent comment fixture")

    async def authorize(self, principal: Principal, project_id: UUID) -> None:
        if str(project_id) != self.dataset["project"]["id"] or not any(
            member["user_id"] == principal.user_id and member["status"] == "ACTIVE"
            for member in self.dataset["members"]
        ):
            raise failure("TARGET_ACCESS_DENIED", 403)

    def _entity(self, collection: str, identifier) -> dict:
        try:
            canonical = str(UUID(str(identifier)))
        except (ValueError, TypeError, AttributeError) as exc:
            raise failure("CONTEXT_INVALID") from exc
        for row in self.dataset[collection]:
            if row["id"] == canonical:
                return deepcopy(row)
        # Do not reveal whether an unknown ID exists in another project.
        raise failure("TARGET_ACCESS_DENIED", 403)

    def _page(self, rows: list[dict], parameters: dict) -> dict:
        pagination = ChatPagination.model_validate(parameters)
        start = (pagination.page - 1) * pagination.page_size
        items = rows[start : start + pagination.page_size]
        return {
            "items": items,
            "total": len(rows),
            **pagination.model_dump(),
            "has_more": start + len(items) < len(rows),
            "complete": start == 0 and len(items) == len(rows),
        }

    def _search(self, parameters: dict) -> dict:
        query = ChatTaskSearch.model_validate(parameters)
        if query.state_id and query.state_id not in {
            row["id"] for row in self.dataset["project"]["workflow_states"]
        }:
            raise failure("TARGET_ACCESS_DENIED", 403)
        if query.assignee_id and query.assignee_id not in {
            row["user_id"] for row in self.dataset["members"] if row["status"] == "ACTIVE"
        }:
            raise failure("TARGET_ACCESS_DENIED", 403)
        if query.sprint_id:
            self._entity("sprints", query.sprint_id)
        rows = []
        for task in self.dataset["tasks"]:
            searchable = f"{task['code']} {task['title']} {task['description']}".casefold()
            if (
                (query.search and query.search.casefold() not in searchable)
                or (query.state_id and task["state_id"] != query.state_id)
                or (query.assignee_id and query.assignee_id not in task["assignee_ids"])
                or (query.sprint_id and task["sprint_id"] != query.sprint_id)
                or (query.priority and task["priority"] != query.priority)
                or (query.is_blocked is not None and task["is_blocked"] != query.is_blocked)
                or (
                    query.due_date_from
                    and (task["due_date"] is None or task["due_date"] < query.due_date_from)
                )
                or (
                    query.due_date_to
                    and (task["due_date"] is None or task["due_date"] > query.due_date_to)
                )
            ):
                continue
            item = deepcopy(task)
            if not query.include_details:
                item["description"] = ""
                item["acceptance_criteria"] = ""
                item["dependencies"] = []
                item.pop("description_html", None)
            rows.append(item)
        return self._page(rows, {"page": query.page, "page_size": query.page_size})

    def _progress(self, observed_at: datetime, sprint_id=None) -> dict:
        if sprint_id is not None:
            sprint = self._entity("sprints", sprint_id)
            rows = [row for row in self.dataset["tasks"] if row["id"] in sprint["task_ids"]]
        else:
            rows = self.dataset["tasks"]
        completed = [row for row in rows if row["status"] == "COMPLETED"]
        remaining = sum(row["story_points"] or 0 for row in rows if row not in completed)
        observed = observed_at.isoformat()
        return {
            "sprint_id": str(sprint_id) if sprint_id else None,
            "total_tasks": len(rows),
            "completed_tasks": len(completed),
            "blocked_tasks": [deepcopy(row) for row in rows if row["is_blocked"]],
            "metrics": [
                {
                    "name": "completion_percent",
                    "value": round(len(completed) / len(rows) * 100, 2) if rows else 0,
                    "unit": "percent",
                    "observed_at": observed,
                },
                {
                    "name": "remaining_points",
                    "value": remaining,
                    "unit": "points",
                    "observed_at": observed,
                },
            ],
            "as_of": observed,
            "complete": True,
        }

    async def fetch(
        self, domain: str, principal: Principal, project_id: UUID, **parameters
    ) -> ChatContextDocument:
        await self.authorize(principal, project_id)
        observed_at = self._now()
        project = self.dataset["project"]
        try:
            if domain == "tasks":
                data = self._search(parameters)
            elif domain == "task" and set(parameters) == {"task_id"}:
                data = self._entity("tasks", parameters["task_id"])
            elif domain == "sprint" and set(parameters) == {"sprint_id"}:
                data = self._entity("sprints", parameters["sprint_id"])
            elif domain == "sprints":
                data = self._page(deepcopy(self.dataset["sprints"]), parameters)
            elif domain == "comments" and "task_id" in parameters:
                task = self._entity("tasks", parameters["task_id"])
                data = self._page(
                    [
                        deepcopy(row)
                        for row in self.dataset["comments"]
                        if row["task_id"] == task["id"]
                    ],
                    {key: value for key, value in parameters.items() if key != "task_id"},
                )
                data["task_id"] = task["id"]
            elif domain == "progress" and parameters.keys() <= {"sprint_id"}:
                data = self._progress(observed_at, **parameters)
            elif parameters:
                raise failure("CONTEXT_INVALID")
            elif domain == "project":
                data = deepcopy(project)
            elif domain == "team":
                members = deepcopy(self.dataset["members"])
                business_date = (
                    observed_at.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
                )
                terminal = {"COMPLETED", "CANCELLED"}
                tasks = self.dataset["tasks"]
                for member in members:
                    uid = member["user_id"]
                    assigned = [task for task in tasks if uid in task["assignee_ids"]]
                    member.setdefault("assigned_task_count", len(assigned))
                    member.setdefault(
                        "completed_task_count",
                        sum(1 for task in assigned if task["status"] == "COMPLETED"),
                    )
                    member.setdefault(
                        "in_progress_task_count",
                        sum(1 for task in assigned if task["status"] in {"STARTED", "REVIEW"}),
                    )
                    member.setdefault(
                        "unstarted_task_count",
                        sum(1 for task in assigned if task["status"] in {"BACKLOG", "UNSTARTED"}),
                    )
                    member.setdefault(
                        "blocked_task_count",
                        sum(
                            1
                            for task in assigned
                            if task["is_blocked"] and task["status"] not in terminal
                        ),
                    )
                    member.setdefault(
                        "overdue_task_count",
                        sum(
                            1
                            for task in assigned
                            if task["due_date"]
                            and task["due_date"] < business_date
                            and task["status"] not in terminal
                        ),
                    )
                data = {
                    "members": members,
                    "capacity_unit": "hours/week",
                    "workload_unit": "points",
                    "capacity": sum(m["capacity"] for m in members),
                    "workload": sum(m["workload"] for m in members),
                    "complete": True,
                }
            elif domain == "permissions":
                member = next(
                    row for row in self.dataset["members"] if row["user_id"] == principal.user_id
                )
                actions = deepcopy(self.dataset["permissions"][member["role"]])
                data = {
                    "actor_id": principal.user_id,
                    "actions": actions,
                    "allowed_actions": [key for key, allowed in actions.items() if allowed],
                }
            elif domain == "github_activity" and self.settings.github_context_enabled:
                data = deepcopy(self.dataset["development"])
            else:
                raise failure("CONTEXT_INVALID")
        except (ValidationError, TypeError, ValueError) as exc:
            raise failure("CONTEXT_INVALID") from exc
        data["project_id"] = str(project_id)
        for row in data.get("items", []):
            row["project_id"] = str(project_id)
        if domain == "project":
            for row in data["workflow_states"]:
                row["project_id"] = str(project_id)
        document = ChatContextDocument(
            domain=domain,
            as_of=observed_at,
            status="available",
            source_version="mock.chat.v1",
            data=data,
            warning="Dữ liệu minh họa trong môi trường phát triển; chưa xác minh dữ liệu thực tế.",
        )
        if len(document.model_dump_json().encode()) > self.settings.max_context_bytes:
            raise failure("CONTEXT_INVALID")
        if (
            datetime.now(UTC) - observed_at
        ).total_seconds() > self.settings.context_max_age_seconds:
            raise failure("CONTEXT_STALE")
        return document
