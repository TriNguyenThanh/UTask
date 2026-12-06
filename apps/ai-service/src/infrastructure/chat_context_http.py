"""Bounded REST reads for project chat; URLs and credentials stay outside tools."""

import json
from datetime import UTC, datetime
from uuid import UUID

import httpx
from pydantic import ValidationError

from config import WORK_TARGET_URL, Settings
from errors import failure
from models.chat_context import ChatContextDocument, ChatPagination, ChatTaskSearch
from models.chat_context_data import SCHEMAS
from models.security import Principal

from .context_http import InternalContextAdapter, _select_fields

WORK_CHAT_DOMAINS = frozenset(
    {"project", "tasks", "task", "team", "progress", "sprints", "sprint", "comments", "permissions"}
)


class HttpChatContextAdapter:
    def __init__(self, settings: Settings, client: httpx.AsyncClient):
        self.settings = settings
        self.transport = InternalContextAdapter(settings, client)

    def _url(self, project_id: UUID, suffix: str) -> str:
        return (
            WORK_TARGET_URL.format(target_type="project", target_id=str(UUID(str(project_id))))
            + suffix
        )

    async def authorize(self, principal: Principal, project_id: UUID) -> None:
        payload, _ = await self.transport._request(
            "POST",
            self._url(project_id, "/authorize"),
            principal,
            self.settings.work_service_key,
            body={"action": "ai.analyze", "intent": "chat_context"},
        )
        expected = {
            "target_type": "project",
            "target_id": str(project_id),
            "action": "ai.analyze",
            "allowed": True,
        }
        decision = payload.get("data")
        if payload.get("success") is not True or not isinstance(decision, dict):
            raise failure("CONTEXT_INVALID")
        if set(decision) != set(expected) or type(decision.get("allowed")) is not bool:
            raise failure("CONTEXT_INVALID")
        if any(decision[key] != expected[key] for key in expected if key != "allowed"):
            raise failure("CONTEXT_INVALID")
        if decision["allowed"] is not True:
            raise failure("TARGET_ACCESS_DENIED", 403)

    def _parameters(self, domain: str, parameters: dict) -> dict:
        try:
            if domain == "tasks":
                return ChatTaskSearch.model_validate(parameters).model_dump(exclude_none=True)
            if domain in {"sprints", "comments"}:
                values = dict(parameters)
                result = {}
                if domain == "comments":
                    result["task_id"] = str(UUID(values.pop("task_id")))
                result.update(ChatPagination.model_validate(values).model_dump())
                return result
            allowed = {"task": {"task_id"}, "sprint": {"sprint_id"}, "progress": {"sprint_id"}}.get(
                domain, set()
            )
            if parameters.keys() - allowed or (
                domain in {"task", "sprint"} and parameters.keys() != allowed
            ):
                raise ValueError("Unexpected query parameters")
            return {key: str(UUID(value)) for key, value in parameters.items()}
        except (ValidationError, ValueError, TypeError, KeyError, AttributeError) as exc:
            raise failure("CONTEXT_INVALID") from exc

    @staticmethod
    def _validate_scope(
        document: ChatContextDocument,
        domain: str,
        project_id: UUID,
        principal: Principal,
        query: dict,
    ) -> None:
        if document.domain != domain or document.data.get("project_id") != str(project_id):
            raise ValueError("Context scope mismatch")
        if domain in {"task", "sprint"} and document.data.get("id") != query[domain + "_id"]:
            raise ValueError("Target mismatch")
        if domain == "comments" and document.data.get("task_id") != query["task_id"]:
            raise ValueError("Comment subject mismatch")
        if domain == "progress" and document.data.get("sprint_id") != query.get("sprint_id"):
            raise ValueError("Progress scope mismatch")
        if domain == "permissions" and document.data.get("actor_id") != principal.user_id:
            raise ValueError("Actor mismatch")
        if document.status == "partial" and not document.warning:
            raise ValueError("Missing partial warning")

    async def fetch(
        self, domain: str, principal: Principal, project_id: UUID, **parameters
    ) -> ChatContextDocument:
        if domain not in WORK_CHAT_DOMAINS:
            raise failure("CONTEXT_INVALID")
        query = self._parameters(domain, parameters)
        await self.authorize(principal, project_id)
        url = str(httpx.URL(self._url(project_id, f"/contexts/{domain}")).copy_merge_params(query))
        raw, _ = await self.transport._request(
            "GET", url, principal, self.settings.work_service_key
        )
        try:
            if not {"domain", "as_of", "status", "source_version", "data", "warning"} <= raw.keys():
                raise ValueError("Incomplete context document")
            document = ChatContextDocument.model_validate(raw)
            self._validate_scope(document, domain, project_id, principal, query)
            if document.status == "stale":
                raise failure("CONTEXT_STALE")
            if document.status in {"missing", "unavailable"}:
                raise failure("CONTEXT_UNAVAILABLE", retryable=document.status == "unavailable")
            document = document.model_copy(
                update={"data": validate_chat_data(domain, document.data)}
            )
            if domain in {"tasks", "sprints", "comments"} and (
                document.data["page"] != query["page"]
                or document.data["page_size"] != query["page_size"]
            ):
                raise ValueError("Unexpected page")
        except (ValidationError, ValueError, TypeError, KeyError) as exc:
            raise failure("CONTEXT_INVALID") from exc
        age = (datetime.now(UTC) - document.as_of).total_seconds()
        if age < -5:
            raise failure("CONTEXT_INVALID")
        if document.status == "stale" or age > self.settings.context_max_age_seconds:
            raise failure("CONTEXT_STALE")
        if document.status in {"missing", "unavailable"}:
            raise failure("CONTEXT_UNAVAILABLE", retryable=document.status == "unavailable")
        return document


def _normalize_task_fields(domain: str, raw: dict) -> dict:
    data = dict(raw)
    if domain in {"task", "tasks"}:
        rows = [data] if domain == "task" else data.get("items", [])
        for index, item in enumerate(rows):
            row = dict(item)
            row["due_date"] = row.get("deadline", row.get("due_date"))
            row["story_points"] = row.get("estimate_points", row.get("story_points"))
            if domain == "task":
                data = row
            else:
                data["items"] = [*data["items"]]
                data["items"][index] = row
    return data


def _validate_pagination(data: dict) -> None:
    count = len(data["items"])
    offset = (data["page"] - 1) * data["page_size"]
    if count > data["page_size"] or count > max(0, data["total"] - offset):
        raise ValueError("Inconsistent page size")
    if data["has_more"] != (offset + count < data["total"]):
        raise ValueError("Inconsistent remaining page indicator")
    if data["complete"] != (offset == 0 and count == data["total"]):
        raise ValueError("Inconsistent complete indicator")


def validate_chat_data(domain: str, raw: dict) -> dict:
    data = _normalize_task_fields(domain, raw)
    schema = SCHEMAS[domain]
    data = schema.model_validate_json(
        json.dumps(_select_fields(data, schema), allow_nan=False), strict=True
    ).model_dump(mode="json")
    if domain in {"tasks", "sprints", "comments"} and any(
        row.get("project_id", data["project_id"]) != data["project_id"] for row in data["items"]
    ):
        raise ValueError("Cross-project item")
    if domain == "comments" and any(row["task_id"] != data["task_id"] for row in data["items"]):
        raise ValueError("Cross-task comment")
    if domain in {"tasks", "sprints", "comments"}:
        _validate_pagination(data)
    if domain == "project" and any(
        state.get("project_id") not in {None, data["project_id"]}
        for state in data["workflow_states"]
    ):
        raise ValueError("Cross-project workflow state")
    if domain == "permissions" and set(data["allowed_actions"]) != {
        key for key, allowed in data["actions"].items() if allowed
    }:
        raise ValueError("Inconsistent action permissions")
    return data
