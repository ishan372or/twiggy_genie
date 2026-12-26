from __future__ import annotations
import operator
from typing import Any, Annotated, TypedDict
from langchain_core.tools import BaseTool
from langgraph.graph import MessagesState

class OrderState(TypedDict, total=False):
    """Non-authoritative order context used to guide the conversation."""

    restaurant_id: str | None
    cart_items: list[dict[str, Any]]
    confirmation_id: str | None
    order_id: str | None
    awaiting_confirmation: bool

class PendingConfirmation(TypedDict, total=False):
    confirmation_id: str
    preview: dict[str, Any]
    status: str

class GenieState(MessagesState):
    """Checkpointed conversation state.

    The user's bearer token is deliberately absent. Authentication and MCP
    tools are supplied through LangGraph's per-invocation runtime context.
    Cart, order, and confirmation values here are conversational hints only;
    the commerce backend remains authoritative.
    """
    conversation_id: str
    order: Annotated[OrderState, operator.or_]
    tool_calls: Annotated[list[dict[str, Any]], operator.add]
    needs_clarification: bool
    clarification_question: str | None
    pending_confirmation: PendingConfirmation | None
    final_response: str
    tool_round: int
    max_tool_rounds: int
    model_error: bool

class GenieRuntimeContext(TypedDict, total=False):
    """Request-scoped values passed to nodes without checkpointing secrets."""
    model: Any
    tools: list[BaseTool]
    max_history_messages: int
    max_history_chars: int
    max_tool_result_chars: int
