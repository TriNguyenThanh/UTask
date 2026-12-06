"""Trạng thái lượt chat; chỉ nội dung hành động được lưu bền vững."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field
from typing_extensions import TypedDict

from .chat import ChatAction, ChatAnswer, ChatClarification, PublicChatPlan
from .common import StrictModel


class ChatPlanResult(StrictModel):
    kind: Literal["plan"]
    message: str = Field(min_length=1, max_length=16000)
    plan: PublicChatPlan


class ChatReadSource(StrictModel):
    domain: str
    as_of: AwareDatetime
    source_version: str | None = None
    status: str
    warning: str | None = None


ChatTurnResult = Annotated[
    ChatAnswer | ChatClarification | ChatPlanResult, Field(discriminator="kind")
]


class ChatTurnError(TypedDict, total=False):
    code: str
    message: str
    status_code: Annotated[int, Field(ge=400, le=599)]
    details: dict[str, object]
    retryable: bool
    request_id: str | None


class ChatTurnResponse(StrictModel):
    turn_id: UUID
    session_id: UUID
    project_id: UUID
    status: Literal["queued", "running", "succeeded", "failed", "cancelled", "expired"]
    created_at: datetime
    updated_at: datetime
    expires_at: datetime
    result: ChatTurnResult | None = None
    sources: list[ChatReadSource] = Field(default_factory=list)
    error: ChatTurnError | None = None


class VerifyChatPlan(StrictModel):
    version: int = Field(ge=1)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class ChatPlanRevision(StrictModel):
    actions: list[ChatAction] = Field(min_length=1, max_length=100)


class ChatErrorBody(StrictModel):
    code: str
    message: str
    details: dict[str, object]
    request_id: str | None
    retryable: bool


class ChatErrorResponse(StrictModel):
    error: ChatErrorBody
