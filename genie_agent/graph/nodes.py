from __future__ import annotations
import json
import logging
from time import perf_counter
from typing import Any
from uuid import uuid4
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langgraph.runtime import Runtime
from langgraph.types import interrupt
from .prompts import SYSTEM_PROMPT
from .state import GenieRuntimeContext, GenieState, PendingConfirmation

logger = logging.getLogger("twiggy.agent.graph")

def _context(runtime: Runtime[GenieRuntimeContext]) -> GenieRuntimeContext:
    return runtime.context or {}

def _content_text(message: BaseMessage | None) -> str:
    if message is None:
        return ""
    content = message.content
    if isinstance(content, str):
        return content.strip()
    return " ".join(
        str(block.get("text", block)) if isinstance(block, dict) else str(block)
        for block in content
    ).strip()

def _json_value(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "dict"):
        return value.dict()
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)

def _serialized(value: Any) -> str:
    return json.dumps(_json_value(value), ensure_ascii=False, default=str)


def _compact_tool_content(value: Any, max_chars: int = 12000) -> str:
    """Keep tool context useful without replaying unbounded backend payloads."""
    serialized = _serialized(value)
    if len(serialized) <= max_chars:
        return serialized
    normalized = _json_value(value)
    if isinstance(normalized, list):
        normalized = {
            "items": normalized[:10],
            "truncated": True,
            "returned_item_count": len(normalized),
        }
    elif isinstance(normalized, dict):
        normalized = dict(normalized)
        for key, item in list(normalized.items()):
            if isinstance(item, list) and len(item) > 10:
                normalized[key] = item[:10]
                normalized[f"{key}_truncated_count"] = len(item)
        normalized["truncated_for_model"] = True
    compacted = _serialized(normalized)
    if len(compacted) <= max_chars:
        return compacted
    return _serialized({"truncated_for_model": True, "preview": compacted[: max_chars - 80]})


def _model_messages(messages: list[BaseMessage], max_messages: int = 12, max_chars: int = 24000) -> list[BaseMessage]:
    """Limit old chat context while keeping the active tool-call exchange intact."""
    if len(messages) <= max_messages:
        selected = list(messages)
    else:
        selected = list(messages[-max_messages:])
        if selected and isinstance(selected[0], ToolMessage):
            first_index = messages.index(selected[0])
            if first_index > 0 and isinstance(messages[first_index - 1], AIMessage):
                selected.insert(0, messages[first_index - 1])
    while len(selected) > 2 and sum(len(_content_text(message)) for message in selected) > max_chars:
        selected.pop(0)
    return selected

def _latest_ai_message(state: GenieState) -> AIMessage | None:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, AIMessage):
            return message
    return None

def _tool_map(runtime: Runtime[GenieRuntimeContext]) -> dict[str, Any]:
    return {tool.name: tool for tool in _context(runtime).get("tools", [])}

def _clarification_from_message(message: AIMessage | None) -> str | None:
    text = _content_text(message)
    marker = "CLARIFICATION_REQUIRED:"
    if text.upper().startswith(marker):
        question = text[len(marker):].strip()
        return question or "What details should I use for your request?"
    return None

async def agent_node(state: GenieState, runtime: Runtime[GenieRuntimeContext]) -> dict[str, Any]:
    context = _context(runtime)
    model = context.get("model")
    if model is None:
        raise RuntimeError("A chat model must be supplied in the graph runtime context")
    tools = list(context.get("tools", []))
    messages = _model_messages(
        list(state.get("messages", [])),
        max_messages=int(context.get("max_history_messages", 12)),
        max_chars=int(context.get("max_history_chars", 24000)),
    )
    prompt_chars = len(SYSTEM_PROMPT) + sum(len(_content_text(message)) for message in messages)
    logger.info(
        "Gemini invocation started: model=%s messages=%d prompt_chars=%d tools=%d tool_round=%d",
        getattr(model, "model", "configured"), len(messages), prompt_chars, len(tools),
        state.get("tool_round", 0),
    )
    started = perf_counter()
    try:
        model_with_tools = model.bind_tools(tools)
        response = await model_with_tools.ainvoke(
            [{"role": "system", "content": SYSTEM_PROMPT}, *messages]
        )
    except Exception as exc:
        elapsed = perf_counter() - started
        logger.exception("Gemini invocation failed after %.3fs: %s", elapsed, type(exc).__name__)
        error_text = str(exc).upper()
        if "504" in error_text or "DEADLINE" in error_text or "TIMEOUT" in error_text:
            user_message = "Gemini took too long to respond. Please try again in a moment."
        elif "503" in error_text or "UNAVAILABLE" in error_text:
            user_message = "Gemini is temporarily unavailable. Please try again shortly."
        else:
            user_message = "Genie could not reach Gemini just now. Please try again."
        return {
            "messages": [AIMessage(content=user_message)],
            "final_response": user_message,
            "model_error": True,
        }
    logger.info(
        "Gemini invocation completed in %.3fs: response_chars=%d tool_calls=%d",
        perf_counter() - started, len(_content_text(response)), len(getattr(response, "tool_calls", []) or []),
    )
    if not isinstance(response, AIMessage):
        raise TypeError("The configured chat model must return an AIMessage")
    question = _clarification_from_message(response)
    return {
        "messages": [response],
        "needs_clarification": question is not None,
        "clarification_question": question,
    }

async def tool_node(state: GenieState, runtime: Runtime[GenieRuntimeContext]) -> dict[str, Any]:
    message = _latest_ai_message(state)
    tool_calls = list(getattr(message, "tool_calls", []) or [])
    tools = _tool_map(runtime)
    output_messages: list[ToolMessage] = []
    history: list[dict[str, Any]] = []
    pending: PendingConfirmation | None = state.get("pending_confirmation")

    for call in tool_calls:
        name = str(call.get("name", ""))
        call_id = str(call.get("id") or uuid4())
        args = call.get("args") or {}
        tool = tools.get(name)
        success = False
        if tool is None:
            result: Any = {"error": f"Unknown MCP tool: {name}"}
        else:
            try:
                started = perf_counter()
                result = await tool.ainvoke(args)
                success = True
                logger.info("MCP tool %s completed in %.3fs", name, perf_counter() - started)
            except Exception as exc:
                result = {"error": str(exc), "error_type": type(exc).__name__}

        output_messages.append(
            ToolMessage(
                content=_compact_tool_content(
                    result,
                    int(_context(runtime).get("max_tool_result_chars", 12000)),
                ),
                tool_call_id=call_id,
                name=name or None,
            )
        )
        history.append(
            {
                "tool_call_id": call_id,
                "name": name,
                "args": _json_value(args),
                "success": success,
                "result": _json_value(result),
            }
        )

        if name == "preview_order" and success and isinstance(result, dict):
            confirmation_id = result.get("confirmation_id")
            if confirmation_id:
                pending = {
                    "confirmation_id": str(confirmation_id),
                    "preview": _json_value(result),
                    "status": "awaiting_confirmation",
                }
        elif name == "place_order" and not success and pending is not None:
            pending = {**pending, "status": "stale"}

    update: dict[str, Any] = {
        "messages": output_messages,
        "tool_calls": history,
        "tool_round": state.get("tool_round", 0) + 1,
    }
    if pending is not None:
        update["pending_confirmation"] = pending
        update["order"] = {
            **state.get("order", {}),
            "confirmation_id": pending.get("confirmation_id"),
            "awaiting_confirmation": pending.get("status") == "awaiting_confirmation",
        }
    if any(item["name"] == "place_order" and item["success"] for item in history):
        placed = next(item["result"] for item in history if item["name"] == "place_order" and item["success"])
        order_id = placed.get("id") if isinstance(placed, dict) else None
        update["final_response"] = "Your order has been placed."
    elif state.get("tool_round", 0) + 1 >= state.get("max_tool_rounds", 6):
        update["final_response"] = "I could not complete all of the requested actions within the safe tool limit."
    return update

async def clarification_node(state: GenieState, runtime: Runtime[GenieRuntimeContext]) -> dict[str, Any]:
    question = state.get("clarification_question") or "What detail should I clarify?"
    return {"final_response": question, "needs_clarification": True}

def _confirmation_decision(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, dict):
        for key in ("confirmed", "confirm", "approved"):
            if key in value:
                return _confirmation_decision(value[key])
        value = value.get("response") or value.get("message")
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"yes", "y", "confirm", "confirmed", "place it", "do it"}:
            return True
        if normalized in {"no", "n", "cancel", "reject", "rejected", "stop"}:
            return False
    return None

async def confirmation_node(state: GenieState, runtime: Runtime[GenieRuntimeContext]) -> dict[str, Any]:
    pending = state.get("pending_confirmation") or {}
    confirmation_id = pending.get("confirmation_id")
    if not confirmation_id or pending.get("status") != "awaiting_confirmation":
        return {"final_response": "There is no active order confirmation.", "needs_clarification": False}

    decision = interrupt(
        {
            "type": "order_confirmation",
            "question": "Would you like me to place this order? Reply yes or no.",
            "confirmation_id": confirmation_id,
            "preview": pending.get("preview", {}),
        }
    )
    approved = _confirmation_decision(decision)
    while approved is None:
        decision = interrupt({"type": "order_confirmation", "question": "Please reply yes or no."})
        approved = _confirmation_decision(decision)

    if not approved:
        return {
            "pending_confirmation": {**pending, "status": "rejected"},
            "order": {**state.get("order", {}), "awaiting_confirmation": False},
            "final_response": "No order was placed.",
        }

    call_id = str(uuid4())
    return {
        "messages": [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "place_order",
                        "args": {"confirmation_id": confirmation_id, "explicit_confirmation": True},
                        "id": call_id,
                        "type": "tool_call",
                    }
                ],
            )
        ],
        "pending_confirmation": {**pending, "status": "confirmed"},
        "order": {**state.get("order", {}), "awaiting_confirmation": False},
    }

async def response_node(state: GenieState, runtime: Runtime[GenieRuntimeContext]) -> dict[str, Any]:
    latest_text = _content_text(_latest_ai_message(state))
    if latest_text:
        return {"final_response": latest_text}
    if state.get("final_response"):
        return {}
    return {"final_response": "I could not complete that request."}
