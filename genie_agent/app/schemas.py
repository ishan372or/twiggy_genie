from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str | None = Field(default=None, min_length=1, max_length=10_000)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=200)
    confirmation_response: str | bool | dict[str, Any] | None = None
    request_id: str | None = Field(default=None, min_length=1, max_length=100)


class ChatResponse(BaseModel):
    conversation_id: str
    response: str | None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    needs_clarification: bool = False
    awaiting_confirmation: bool = False
    confirmation: dict[str, Any] | None = None
    interrupted: bool = False
