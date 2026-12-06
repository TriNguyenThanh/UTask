"""Typed, bounded read models for project chat context; no business ownership."""

from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from models.common import StrictModel

ChatContextDomain = Literal[
    "project",
    "tasks",
    "task",
    "team",
    "progress",
    "github_activity",
    "sprints",
    "sprint",
    "comments",
    "permissions",
]


class ChatContextDocument(StrictModel):
    domain: ChatContextDomain
    as_of: AwareDatetime
    status: Literal["available", "partial", "missing", "stale", "unavailable"]
    source_version: str | None = Field(default=None, max_length=200)
    data: dict[str, object] = Field(default_factory=dict)
    warning: str | None = Field(default=None, max_length=1000)


class ChatPagination(StrictModel):
    page: int = Field(default=1, ge=1, le=1000, strict=True)
    page_size: int = Field(default=20, ge=1, le=50, strict=True)


class ChatTaskSearch(ChatPagination):
    search: str = Field(default="", max_length=200)
    state_id: str | None = None
    assignee_id: str | None = None
    sprint_id: str | None = None
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] | None = None
    is_blocked: bool | None = Field(default=None, strict=True)
    due_date_from: str | None = None
    due_date_to: str | None = None
    include_details: bool = Field(default=True, strict=True)

    @model_validator(mode="after")
    def valid_dates(self):
        from datetime import date
        from uuid import UUID

        for name in ("state_id", "assignee_id", "sprint_id"):
            value = getattr(self, name)
            if value is not None and str(UUID(value)) != value:
                raise ValueError("Identifier must be a canonical UUID")
        for value in (self.due_date_from, self.due_date_to):
            if value is not None and date.fromisoformat(value).isoformat() != value:
                raise ValueError("Date must use ISO format")
        if self.due_date_from and self.due_date_to and self.due_date_from > self.due_date_to:
            raise ValueError("Date range is reversed")
        return self
