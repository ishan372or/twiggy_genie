from __future__ import annotations

import hashlib
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langgraph.types import Command

from .agent import get_chat_model
from .mcp_client import mcp_tools
from .schemas import ChatRequest, ChatResponse
from ..graph.workflow import build_workflow


bearer_scheme = HTTPBearer(auto_error=False)
app = FastAPI(title="Twiggy Genie Agent", version="1.0.0")
app.state.workflow = build_workflow()
app.state.model = None


def _thread_id(conversation_id: str, token: str) -> str:
    # Scope checkpoint keys to the authenticated principal without persisting
    # the bearer token or putting it in graph state.
    principal = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return f"{principal}:{conversation_id}"


def _interrupt_value(result: dict[str, Any]) -> dict[str, Any] | None:
    interrupts = result.get("__interrupt__") or []
    if not interrupts:
        return None
    value = getattr(interrupts[0], "value", interrupts[0])
    return value if isinstance(value, dict) else {"value": value}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy", "service": "twiggy-genie-agent"}


@app.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> ChatResponse:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    if payload.message is None and payload.confirmation_response is None:
        raise HTTPException(status_code=422, detail="message or confirmation_response is required")
    if payload.confirmation_response is not None and payload.conversation_id is None:
        raise HTTPException(status_code=422, detail="conversation_id is required to resume confirmation")

    conversation_id = payload.conversation_id or str(uuid4())
    thread_id = _thread_id(conversation_id, credentials.credentials)
    graph_input: Any
    if payload.confirmation_response is not None:
        graph_input = Command(resume=payload.confirmation_response)
    else:
        graph_input = {
            "conversation_id": conversation_id,
            "messages": [{"role": "user", "content": payload.message}],
        }

    model = app.state.model or get_chat_model()
    async with mcp_tools(credentials.credentials) as tools:
        result = await app.state.workflow.ainvoke(
            graph_input,
            config={"configurable": {"thread_id": thread_id}},
            context={"model": model, "tools": tools},
        )

    confirmation = _interrupt_value(result)
    pending = result.get("pending_confirmation") or {}
    return ChatResponse(
        conversation_id=conversation_id,
        response=result.get("final_response") or (confirmation or {}).get("question"),
        tool_calls=result.get("tool_calls", []),
        needs_clarification=bool(result.get("needs_clarification")),
        awaiting_confirmation=bool(confirmation) or pending.get("status") == "awaiting_confirmation",
        confirmation=confirmation,
        interrupted=bool(confirmation),
    )
