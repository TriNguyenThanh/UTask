"""Kiểu cơ sở dùng chung cho hội thoại."""

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
