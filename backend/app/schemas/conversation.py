from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=200)
    thread_id: str | None = Field(default=None, min_length=1, max_length=255)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    thread_id: str
    created_at: datetime
    updated_at: datetime


class ConversationMessageCreate(BaseModel):
    role: str = Field(pattern="^(user|assistant|tool)$")
    content: str = ""
    tool_calls: list[dict[str, Any]] | None = None
    metadata: dict[str, Any] | None = None
    request_id: str | None = Field(default=None, max_length=100)


class ConversationMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None
    metadata: dict[str, Any] | None = Field(
        validation_alias=AliasChoices("message_metadata", "metadata"),
        serialization_alias="metadata",
    )
    request_id: str | None
    created_at: datetime
