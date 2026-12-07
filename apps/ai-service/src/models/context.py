"""Các kiểu dữ liệu nguồn được dùng trong context hội thoại."""

from datetime import date
from typing import Annotated

from pydantic import AwareDatetime, Field, StrictFloat, StrictInt, StrictStr

from .common import StrictModel

Identifier = Annotated[
    StrictStr,
    Field(pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"),
]
Text = Annotated[StrictStr, Field(max_length=4000)]
ShortText = Annotated[StrictStr, Field(max_length=300)]
Name = Annotated[StrictStr, Field(max_length=200)]
State = Annotated[StrictStr, Field(max_length=100)]
Number = Annotated[StrictFloat, Field(allow_inf_nan=False)]
NonnegativeNumber = Annotated[Number, Field(ge=0)]
Count = Annotated[StrictInt, Field(ge=0)]


class TaskSummary(StrictModel):
    id: Identifier
    title: ShortText
    status: State
    priority: State = Field(default=None)
    deadline: date | None = None
    estimate_points: NonnegativeNumber | None = None


class ProgressMetric(StrictModel):
    name: State
    value: Number | None
    unit: State
    observed_at: AwareDatetime
