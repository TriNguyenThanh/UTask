"""Giao thức chat tạm và kế hoạch có kiểu; không chứa trạng thái phê duyệt."""

import math
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    field_validator,
    model_serializer,
    model_validator,
)

from models.common import StrictModel

Nonblank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
MessageText = Annotated[Nonblank, Field(max_length=64000)]
ActionId = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,63}$")]
Version = Annotated[int, Field(strict=True, ge=1)]


def _reject_bool(value: object) -> object:
    if isinstance(value, bool):
        raise ValueError("Giá trị số không được là kiểu boolean.")
    return value


def _validate_table_cell(value: object) -> str | int | float | None:
    if value is None:
        return None
    if isinstance(value, str):
        if len(value) > 200:
            raise ValueError("Giá trị ô bảng không vượt quá 200 ký tự.")
        return value
    if isinstance(value, bool):
        raise ValueError("Giá trị ô bảng không nhận kiểu boolean.")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Giá trị số trong bảng phải hữu hạn.")
        return value
    raise ValueError("Giá trị ô bảng chỉ nhận chuỗi, số hoặc null.")


ShortLabel = Annotated[Nonblank, Field(max_length=120)]
FiniteNumber = Annotated[float, Field(allow_inf_nan=False)]
NonnegativeFiniteNumber = Annotated[float, Field(ge=0, allow_inf_nan=False)]
TableCell = Annotated[str | int | float | None, BeforeValidator(_validate_table_cell)]


class ChatMessage(StrictModel):
    role: Literal["user", "assistant"]
    content: MessageText


class TaskTarget(StrictModel):
    kind: Literal["task"] = "task"
    task_id: UUID
    version: Version


class SprintTarget(StrictModel):
    kind: Literal["sprint"] = "sprint"
    sprint_id: UUID
    version: Version


class ProjectTarget(StrictModel):
    kind: Literal["project"] = "project"
    project_id: UUID


class LocalActionReference(StrictModel):
    action_id: ActionId = Field(
        description=(
            "Tham chiếu tới action_id tạo mới trước đó trong cùng plan "
            "(chỉ gồm trường action_id, không kèm kind/task_id/sprint_id/version; "
            "bắt buộc khai báo action_id này trong depends_on)."
        )
    )


TaskReference = TaskTarget | LocalActionReference
SprintReference = SprintTarget | LocalActionReference


class InitialChatTarget(StrictModel):
    type: Literal["task", "sprint"]
    id: UUID


class ChatTurnInput(StrictModel):
    project_id: UUID
    session_id: UUID
    message: MessageText
    history: list[ChatMessage] = Field(default_factory=list, max_length=200)
    initial_target: InitialChatTarget | None = None


class TaskCreateFields(StrictModel):
    title: Annotated[Nonblank, Field(max_length=300)]
    description_html: str = Field(default="", max_length=100000)
    acceptance_criteria: str = Field(default="", max_length=100000)
    type: Literal["TASK", "BUG", "STORY", "SUBTASK"] = "TASK"
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] = "MEDIUM"
    story_points: Annotated[int, Field(strict=True, ge=0, le=2147483647)] | None = None
    due_date: date | None = None
    state_id: UUID | None = None
    assignee_ids: list[UUID] = Field(default_factory=list, max_length=100)
    parent: TaskReference | None = None
    sprint: SprintReference | None = Field(
        default=None,
        description=(
            "Chu kỳ làm việc cần gắn (chỉ đặt khi người dùng yêu cầu; "
            "không gắn chu kỳ đã hoàn thành)."
        ),
    )
    scope_change_reason: str = Field(
        default="",
        max_length=4000,
        description=(
            "Lý do điều chỉnh phạm vi; bắt buộc khác rỗng khi gắn vào chu kỳ đang chạy (ACTIVE), "
            "để trống khi không gắn chu kỳ."
        ),
    )

    @model_validator(mode="after")
    def validate_parent(self):
        if (self.type == "SUBTASK") != (self.parent is not None):
            raise ValueError("Công việc con phải có công việc cha và loại SUBTASK.")
        return self


class PatchFields(StrictModel):
    @model_serializer(mode="wrap")
    def serialize_changes(self, handler):
        values = handler(self)
        return {key: value for key, value in values.items() if key in self.model_fields_set}


class TaskUpdateFields(PatchFields):
    title: Annotated[Nonblank, Field(max_length=300)] | None = None
    description_html: str | None = Field(default=None, max_length=100000)
    acceptance_criteria: str | None = Field(default=None, max_length=100000)
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] | None = None
    story_points: Annotated[int, Field(strict=True, ge=0, le=2147483647)] | None = None
    due_date: date | None = None
    state_id: UUID | None = None
    assignee_ids: list[UUID] | None = Field(default=None, max_length=100)
    sprint: SprintReference | None = Field(
        default=None,
        description=(
            "Chu kỳ làm việc đích (DRAFT/ACTIVE) hoặc null để gỡ khỏi chu kỳ hiện tại; "
            "đổi giữa hai chu kỳ cần tách hai bước."
        ),
    )
    scope_change_reason: str | None = Field(
        default=None,
        max_length=4000,
        description=(
            "Lý do điều chỉnh phạm vi; bắt buộc khác rỗng khi thêm vào hoặc gỡ khỏi chu kỳ "
            "đang chạy (ACTIVE), chỉ điền khi có thay đổi trường sprint."
        ),
    )

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set or any(
            getattr(self, name) is None
            for name in self.model_fields_set - {"story_points", "due_date", "sprint"}
        ):
            raise ValueError("Cần cung cấp trường thay đổi và giá trị hợp lệ.")
        return self


class SprintCreateFields(StrictModel):
    name: Annotated[Nonblank, Field(max_length=200)]
    goal: str = Field(default="", max_length=100000)
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("Ngày kết thúc phải từ ngày bắt đầu trở đi.")
        return self


class SprintUpdateFields(PatchFields):
    name: Annotated[Nonblank, Field(max_length=200)] | None = None
    goal: str | None = Field(default=None, max_length=100000)
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set or any(
            getattr(self, name) is None for name in self.model_fields_set & {"name", "goal"}
        ):
            raise ValueError("Cần cung cấp trường thay đổi và giá trị hợp lệ.")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("Ngày kết thúc phải từ ngày bắt đầu trở đi.")
        return self


class ActionBase(StrictModel):
    action_id: ActionId
    depends_on: list[ActionId] = Field(default_factory=list, max_length=100)


class CreateTaskAction(ActionBase):
    type: Literal["create_task"]
    fields: TaskCreateFields


class UpdateTaskAction(ActionBase):
    type: Literal["update_task"]
    target: TaskTarget
    fields: TaskUpdateFields


class CreateSprintAction(ActionBase):
    type: Literal["create_sprint"]
    fields: SprintCreateFields


class UpdateSprintAction(ActionBase):
    type: Literal["update_sprint"]
    target: SprintTarget
    fields: SprintUpdateFields


class StartSprintAction(ActionBase):
    type: Literal["start_sprint"]
    target: SprintTarget


class CompleteSprintAction(ActionBase):
    type: Literal["complete_sprint"]
    target: SprintTarget
    unfinished_tasks: Literal["backlog", "move"]
    target_sprint: SprintReference | None = None

    @model_validator(mode="after")
    def validate_destination(self):
        if (self.unfinished_tasks == "move") != (self.target_sprint is not None):
            raise ValueError("Cần chọn chu kỳ nhận công việc còn dang dở khi chuyển việc.")
        return self


class AddCommentAction(ActionBase):
    type: Literal["add_comment"]
    target: TaskTarget | ProjectTarget | LocalActionReference
    content_html: Annotated[Nonblank, Field(max_length=100000)]
    mentioned_user_ids: list[UUID] = Field(default_factory=list, max_length=100)


ChatAction = Annotated[
    CreateTaskAction
    | UpdateTaskAction
    | CreateSprintAction
    | UpdateSprintAction
    | StartSprintAction
    | CompleteSprintAction
    | AddCommentAction,
    Field(discriminator="type"),
]
ACTIONS_ADAPTER = TypeAdapter(list[ChatAction])


class ChatSource(StrictModel):
    domain: str = Field(max_length=64)
    as_of: AwareDatetime
    source_version: str | None = Field(default=None, max_length=200)


class DashboardKpiItem(StrictModel):
    label: Annotated[Nonblank, Field(max_length=80)]
    value: FiniteNumber | None = None
    unit: str = Field(default="", max_length=32)
    context_text: str | None = Field(default=None, max_length=120)
    tone: Literal["neutral", "primary", "success", "warning", "danger"] = "neutral"

    @field_validator("value", mode="before")
    @classmethod
    def check_value_not_bool(cls, value: object) -> object:
        return _reject_bool(value)


class KpiGridVisualization(StrictModel):
    type: Literal["kpi_grid"]
    title: ShortLabel
    subtitle: str | None = Field(default=None, max_length=200)
    items: list[DashboardKpiItem] = Field(min_length=1, max_length=8)


class ChartSeries(StrictModel):
    name: Annotated[Nonblank, Field(max_length=80)]
    values: list[NonnegativeFiniteNumber] = Field(min_length=1, max_length=20)
    tone: Literal["primary", "success", "warning", "danger", "info", "muted"] = "primary"

    @field_validator("values", mode="before")
    @classmethod
    def check_values_not_bool(cls, value: object) -> object:
        if isinstance(value, list):
            for item in value:
                _reject_bool(item)
        return value


class ChartVisualization(StrictModel):
    type: Literal["chart"]
    chart_kind: Literal["bar", "horizontal_bar", "donut", "stacked_bar"]
    title: ShortLabel
    subtitle: str | None = Field(default=None, max_length=200)
    unit: str = Field(default="", max_length=32)
    categories: list[Annotated[Nonblank, Field(max_length=80)]] = Field(min_length=1, max_length=20)
    series: list[ChartSeries] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def validate_dimensions(self):
        expected = len(self.categories)
        if any(len(item.values) != expected for item in self.series):
            raise ValueError("Số lượng giá trị trong mỗi chuỗi phải khớp danh mục.")
        if self.chart_kind == "donut":
            if len(self.series) != 1:
                raise ValueError("Biểu đồ tròn chỉ nhận một chuỗi dữ liệu.")
            if sum(self.series[0].values) <= 0:
                raise ValueError("Biểu đồ tròn cần tổng giá trị dương.")
        return self


class TableColumn(StrictModel):
    key: Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,31}$")]
    label: Annotated[Nonblank, Field(max_length=64)]
    align: Literal["left", "right"] = "left"


class TableVisualization(StrictModel):
    type: Literal["table"]
    title: ShortLabel
    subtitle: str | None = Field(default=None, max_length=200)
    columns: list[TableColumn] = Field(min_length=1, max_length=6)
    rows: list[dict[str, TableCell]] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_rows(self):
        allowed = {col.key for col in self.columns}
        if len(allowed) != len(self.columns):
            raise ValueError("Mã cột trong bảng phải là duy nhất.")
        for row in self.rows:
            if not set(row.keys()) <= allowed:
                raise ValueError("Dòng dữ liệu chỉ được dùng cột đã khai báo.")
        return self


ChatVisualization = Annotated[
    KpiGridVisualization | ChartVisualization | TableVisualization,
    Field(discriminator="type"),
]


class ChatAnswer(StrictModel):
    kind: Literal["answer"]
    message: MessageText
    sources: list[ChatSource] = Field(default_factory=list, max_length=100)
    visualizations: list[ChatVisualization] = Field(default_factory=list, max_length=6)


class ClarificationOption(StrictModel):
    value: Annotated[Nonblank, Field(max_length=200)]
    label: Annotated[Nonblank, Field(max_length=300)]


class ClarificationQuestion(StrictModel):
    question: MessageText
    options: list[ClarificationOption] = Field(
        default_factory=list,
        max_length=100,
        description=(
            "Chỉ dùng khi chọn giữa các đối tượng thực tế đã đọc từ công cụ "
            "(value là đúng UUID đối tượng). Để mảng rỗng [] cho câu hỏi tự do "
            "hoặc lựa chọn không phải đối tượng đã đọc."
        ),
    )


class ChatClarification(StrictModel):
    kind: Literal["clarification"]
    message: MessageText
    questions: list[ClarificationQuestion] = Field(min_length=1, max_length=10)


class ChatPlanOutput(StrictModel):
    kind: Literal["plan"]
    message: MessageText
    actions: list[ChatAction] = Field(min_length=1, max_length=100)


ChatAgentOutput = Annotated[
    ChatAnswer | ChatClarification | ChatPlanOutput, Field(discriminator="kind")
]
CHAT_OUTPUT_ADAPTER = TypeAdapter(ChatAgentOutput)


class PlanSourceVersion(StrictModel):
    domain: Literal["project", "task", "sprint"]
    id: UUID
    version: Version


class ActionSnapshot(StrictModel):
    action_id: ActionId
    before: dict[str, object]
    after: dict[str, object]


class PublicChatPlan(StrictModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    plan_id: UUID
    project_id: UUID
    version: Version
    digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    actions: tuple[ChatAction, ...] = Field(min_length=1, max_length=100)
    snapshots: tuple[ActionSnapshot, ...] = ()
    source_versions: tuple[PlanSourceVersion, ...] = ()
    parent_plan_id: UUID | None = None
    created_at: AwareDatetime
    expires_at: AwareDatetime


class StoredChatPlan(PublicChatPlan):
    owner: str

    def public(self) -> PublicChatPlan:
        return PublicChatPlan.model_validate(self.model_dump(exclude={"owner"}))
