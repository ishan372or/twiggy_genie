from __future__ import annotations
import hashlib
import logging
from time import perf_counter
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langgraph.types import Command
from .agent import get_chat_model
from .mcp_client import (
    MCPAuthenticationError,
    MCPConnectionError,
    close_pooled_mcp_clients,
    mcp_tools,
)
from .config import get_settings
from .conversation_store import ConversationStore, ConversationStoreError
from .schemas import ChatRequest, ChatResponse
from ..graph.workflow import build_workflow

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("twiggy.agent")
settings = get_settings()
bearer_scheme = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting Twiggy Genie Agent (mcp=%s)", get_settings().mcp_server_url)
    try:
        yield
    finally:
        logger.info("Shutting down Twiggy Genie Agent")
        closed = await close_pooled_mcp_clients()
        if closed:
            logger.info("Closed %d remaining MCP client session(s) on shutdown", closed)


app = FastAPI(title="Twiggy Genie Agent", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=bool(settings.cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)
app.state.workflow = build_workflow()
app.state.model = None


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled agent error: %s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})

def _thread_id(conversation_id: str, token: str) -> str:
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
    settings = get_settings()
    store = ConversationStore(credentials.credentials, settings)
    started = perf_counter()
    try:
        if payload.conversation_id:
            conversation = await store.get(payload.conversation_id)
            conversation_id = payload.conversation_id
            thread_id = conversation["thread_id"]
        else:
            provisional_id = str(uuid4())
            thread_id = _thread_id(provisional_id, credentials.credentials)
            conversation = await store.create(
                title=(payload.message or "New conversation")[:200],
                thread_id=thread_id,
            )
            conversation_id = conversation["id"]
        if payload.request_id:
            existing_messages = await store.messages(conversation_id)
            existing_user = next(
                (item for item in existing_messages
                 if item.get("role") == "user" and item.get("request_id") == payload.request_id),
                None,
            )
            if existing_user is not None:
                assistant_messages = [item for item in existing_messages if item.get("role") == "assistant"]
                latest = assistant_messages[-1] if assistant_messages else {}
                metadata = latest.get("metadata") or {}
                return ChatResponse(
                    conversation_id=conversation_id,
                    response=latest.get("content") or None,
                    tool_calls=latest.get("tool_calls") or [],
                    needs_clarification=bool(metadata.get("needs_clarification")),
                    awaiting_confirmation=bool(metadata.get("awaiting_confirmation")),
                    confirmation=metadata.get("confirmation"),
                    interrupted=bool(metadata.get("interrupted")),
                )
        if payload.message is not None:
            await store.append(
                conversation_id, role="user", content=payload.message, request_id=payload.request_id
            )
        else:
            await store.append(
                conversation_id,
                role="user",
                content=str(payload.confirmation_response),
                request_id=payload.request_id,
            )
        graph_input: Any
        if payload.confirmation_response is not None:
            graph_input = Command(resume=payload.confirmation_response)
        else:
            graph_input = {
                "conversation_id": conversation_id,
                "max_tool_rounds": settings.agent_max_tool_rounds,
                "messages": [{"role": "user", "content": payload.message}],
            }

        model = app.state.model or get_chat_model(settings)
        async with mcp_tools(credentials.credentials, settings=settings) as tools:
            result = await app.state.workflow.ainvoke(
                graph_input,
                config={"configurable": {"thread_id": thread_id}},
                context={
                    "model": model,
                    "tools": tools,
                    "max_history_messages": settings.gemini_max_history_messages,
                    "max_history_chars": settings.gemini_max_history_messages * 2000,
                    "max_tool_result_chars": settings.gemini_max_tool_result_chars,
                },
            )

        confirmation = _interrupt_value(result)
        pending = result.get("pending_confirmation") or {}
        response = ChatResponse(
            conversation_id=conversation_id,
            response=result.get("final_response") or (confirmation or {}).get("question"),
            tool_calls=result.get("tool_calls", []),
            needs_clarification=bool(result.get("needs_clarification")),
            awaiting_confirmation=bool(confirmation) or pending.get("status") == "awaiting_confirmation",
            confirmation=confirmation,
            interrupted=bool(confirmation),
        )
        await store.append(
            conversation_id,
            role="assistant",
            content=response.response or "",
            request_id=payload.request_id,
            tool_calls=response.tool_calls,
            metadata={
                "needs_clarification": response.needs_clarification,
                "awaiting_confirmation": response.awaiting_confirmation,
                "confirmation": response.confirmation,
                "interrupted": response.interrupted,
            },
        )
        logger.info("Chat request completed in %.3fs", perf_counter() - started)
        return response
    except MCPAuthenticationError as exc:
        logger.warning("MCP authentication failed: %s", exc)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication rejected by MCP server") from exc
    except MCPConnectionError as exc:
        logger.warning("MCP connection failed: %s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="MCP server is currently unavailable") from exc
    except ConversationStoreError as exc:
        logger.warning("Conversation store error: %s", exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Conversation service is currently unavailable") from exc
    except RuntimeError as exc:
        logger.error("Agent configuration error: %s", type(exc).__name__)
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Agent service is not fully configured") from exc
