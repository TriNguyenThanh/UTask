"""Allowlisted owner data, validated before it reaches a chat tool."""

from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictBool, StrictInt, StrictStr

from models.common import StrictModel
from models.context import Identifier, NonnegativeNumber, ProgressMetric, TaskSummary

Text = Annotated[StrictStr, Field(max_length=4000)]
Name = Annotated[StrictStr, Field(max_length=300)]
Version = Annotated[StrictInt, Field(ge=0)]
Ids = Annotated[list[Identifier], Field(max_length=100)]


class ScopedData(StrictModel):
    project_id: Identifier


class WorkflowState(StrictModel):
    id: Identifier
    name: Name
    group: StrictStr
    is_default: StrictBool
    project_id: Identifier | None = None


class ProjectData(ScopedData):
    id: Identifier
    identifier: Name
    name: Name
    description: Text
    goals: Text
    version: Version
    start_date: date | None
    end_date: date | None
    default_state_id: Identifier | None
    workflow_states: list[WorkflowState] = Field(max_length=100)


class TaskData(ScopedData):
    id: Identifier
    code: Name
    title: Name
    description: Text = ""
    acceptance_criteria: Text = ""
    state_id: Identifier
    status: StrictStr
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"]
    due_date: date | None
    story_points: NonnegativeNumber | None
    version: Version
    assignee_ids: Ids
    dependencies: Ids = Field(default_factory=list)
    sprint_id: Identifier | None
    parent_id: Identifier | None
    is_blocked: StrictBool


class SprintData(ScopedData):
    id: Identifier
    name: Name
    goal: Text
    status: Literal["DRAFT", "ACTIVE", "COMPLETED"]
    start_date: date | None
    end_date: date | None
    task_ids: Ids
    version: Version


class MemberData(StrictModel):
    user_id: Identifier
    display_name: Name
    role: Literal["LEADER", "MEMBER"]
    status: Literal["ACTIVE"]
    capacity: NonnegativeNumber
    workload: NonnegativeNumber
    assigned_task_count: Version | None = None
    completed_task_count: Version | None = None
    in_progress_task_count: Version | None = None
    unstarted_task_count: Version | None = None
    blocked_task_count: Version | None = None
    overdue_task_count: Version | None = None


class TeamData(ScopedData):
    members: list[MemberData] = Field(max_length=100)
    capacity: NonnegativeNumber
    workload: NonnegativeNumber
    capacity_unit: Literal["hours/week"]
    workload_unit: Literal["points"]


class ProgressData(ScopedData):
    metrics: list[ProgressMetric] = Field(max_length=100)
    blocked_tasks: list[TaskSummary] = Field(max_length=100)
    completed_tasks: Version
    total_tasks: Version
    as_of: AwareDatetime
    sprint_id: Identifier | None = None


class CommentData(ScopedData):
    task_id: Identifier
    id: Identifier
    user_id: Identifier
    content: Text
    mention_ids: Ids
    created_at: AwareDatetime


class PermissionsData(ScopedData):
    actor_id: Identifier
    actions: dict[StrictStr, StrictBool]
    allowed_actions: list[StrictStr]


class TaskPage(ScopedData):
    items: list[TaskData] = Field(max_length=50)
    total: Version
    page: Annotated[StrictInt, Field(ge=1, le=1000)]
    page_size: Annotated[StrictInt, Field(ge=1, le=50)]
    has_more: StrictBool
    complete: StrictBool


class SprintPage(ScopedData):
    items: list[SprintData] = Field(max_length=50)
    total: Version
    page: Annotated[StrictInt, Field(ge=1, le=1000)]
    page_size: Annotated[StrictInt, Field(ge=1, le=50)]
    has_more: StrictBool
    complete: StrictBool


class CommentPage(ScopedData):
    task_id: Identifier
    items: list[CommentData] = Field(max_length=50)
    total: Version
    page: Annotated[StrictInt, Field(ge=1, le=1000)]
    page_size: Annotated[StrictInt, Field(ge=1, le=50)]
    has_more: StrictBool
    complete: StrictBool


SCHEMAS = {
    "project": ProjectData,
    "task": TaskData,
    "tasks": TaskPage,
    "team": TeamData,
    "progress": ProgressData,
    "sprints": SprintPage,
    "sprint": SprintData,
    "comments": CommentPage,
    "permissions": PermissionsData,
}
