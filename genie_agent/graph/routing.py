from __future__ import annotations
from typing import Literal
from .nodes import _latest_ai_message
from .state import GenieState

def route_after_agent(state: GenieState) -> Literal["tools", "clarification", "response"]:
    if state.get("model_error"):
        return "response"
    if state.get("needs_clarification"):
        return "clarification"
    message = _latest_ai_message(state)
    if message is not None and getattr(message, "tool_calls", None):
        return "tools"
    return "response"

def route_after_tools(state: GenieState) -> Literal["confirmation", "agent", "response"]:
    pending = state.get("pending_confirmation") or {}
    if pending.get("status") == "awaiting_confirmation":
        return "confirmation"
    if pending.get("status") == "confirmed":
        return "response"
    if state.get("tool_round", 0) >= state.get("max_tool_rounds", 6):
        return "response"
    return "agent"

def route_after_confirmation(state: GenieState) -> Literal["tools", "response"]:
    status = (state.get("pending_confirmation") or {}).get("status")
    if status == "confirmed":
        return "tools"
    return "response"
