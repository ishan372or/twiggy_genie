from __future__ import annotations

import asyncio

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from genie_agent.graph.workflow import build_workflow


def run(coro):
    return asyncio.run(coro)


class FakeModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.bound_tools = None

    def bind_tools(self, tools):
        self.bound_tools = list(tools)
        return self

    async def ainvoke(self, messages):
        return self.responses.pop(0)


class FakeTool:
    def __init__(self, name, result=None, error=None):
        self.name = name
        self.result = result
        self.error = error
        self.calls = []

    async def ainvoke(self, args):
        self.calls.append(args)
        if self.error:
            raise self.error
        return self.result


class FailingModel(FakeModel):
    def bind_tools(self, tools):
        return self

    async def ainvoke(self, messages):
        raise RuntimeError("504 DEADLINE_EXCEEDED")


def invoke(graph, model, tools, thread_id="test-thread", input_value=None):
    return run(
        graph.ainvoke(
            input_value
            or {"conversation_id": "conversation-1", "messages": [HumanMessage(content="hello")]},
            config={"configurable": {"thread_id": thread_id}},
            context={"model": model, "tools": tools},
        )
    )


def test_agent_response_without_tools_ends_with_response():
    model = FakeModel([AIMessage(content="Here is the answer.")])
    result = invoke(build_workflow(), model, [])
    assert result["final_response"] == "Here is the answer."
    assert model.bound_tools == []


def test_model_timeout_returns_a_user_facing_response():
    result = invoke(build_workflow(), FailingModel([]), [])
    assert result["model_error"] is True
    assert "too long" in result["final_response"]


def test_one_and_multiple_tool_calls_are_dynamic_and_recorded():
    search = FakeTool("search_restaurants", [{"id": "r1"}])
    menu = FakeTool("get_menu", [{"id": "d1"}])
    model = FakeModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "search_restaurants", "args": {"city": "Pune"}, "id": "call-1"},
                    {"name": "get_menu", "args": {"restaurant_id": "r1"}, "id": "call-2"},
                ],
            ),
            AIMessage(content="I found the restaurant and menu."),
        ]
    )
    result = invoke(build_workflow(), model, [search, menu])
    assert [item["name"] for item in result["tool_calls"]] == ["search_restaurants", "get_menu"]
    assert [item["tool_call_id"] for item in result["tool_calls"]] == ["call-1", "call-2"]
    assert search.calls == [{"city": "Pune"}]
    assert menu.calls == [{"restaurant_id": "r1"}]
    assert result["final_response"] == "I found the restaurant and menu."


def test_tool_errors_become_model_visible_results():
    failing = FakeTool("view_cart", error=RuntimeError("backend unavailable"))
    model = FakeModel(
        [
            AIMessage(content="", tool_calls=[{"name": "view_cart", "args": {}, "id": "call-1"}]),
            AIMessage(content="I could not access the cart."),
        ]
    )
    result = invoke(build_workflow(), model, [failing])
    assert result["tool_calls"][0]["success"] is False
    assert "backend unavailable" in result["tool_calls"][0]["result"]["error"]
    assert result["final_response"] == "I could not access the cart."


def test_gemini_ai_message_metadata_survives_tool_roundtrip():
    cart = FakeTool("default_api:view_cart", {"items": []})
    original = AIMessage(
        content="",
        tool_calls=[{"name": "default_api:view_cart", "args": {}, "id": "gemini-call-1"}],
        additional_kwargs={
            "__gemini_function_call_thought_signatures__": {
                "gemini-call-1": "opaque-signature"
            }
        },
    )
    model = FakeModel([original, AIMessage(content="Your cart is empty.")])
    result = invoke(build_workflow(), model, [cart])
    preserved = next(message for message in result["messages"] if isinstance(message, AIMessage))
    assert preserved.tool_calls[0]["id"] == "gemini-call-1"
    assert preserved.additional_kwargs == original.additional_kwargs
    assert cart.calls == [{}]


def test_clarification_is_one_focused_question():
    model = FakeModel([AIMessage(content="CLARIFICATION_REQUIRED: Which city should I search?")])
    result = invoke(build_workflow(), model, [])
    assert result["needs_clarification"] is True
    assert result["final_response"] == "Which city should I search?"


def _confirmation_model():
    return FakeModel(
        [
            AIMessage(
                content="",
                tool_calls=[{"name": "preview_order", "args": {}, "id": "preview-1"}],
            ),
            AIMessage(content="Your order has been placed."),
        ]
    )


def test_confirmation_interrupt_resumes_to_place_order():
    preview = FakeTool("preview_order", {"confirmation_id": "confirmation-1", "total_amount": 250})
    place = FakeTool("place_order", {"id": "order-1", "status": "pending"})
    model = _confirmation_model()
    graph = build_workflow()
    first = invoke(graph, model, [preview, place], thread_id="confirm-thread")
    assert first["__interrupt__"][0].value["type"] == "order_confirmation"
    assert place.calls == []

    resumed = invoke(
        graph,
        model,
        [preview, place],
        thread_id="confirm-thread",
        input_value=Command(resume="yes"),
    )
    assert place.calls == [{"confirmation_id": "confirmation-1", "explicit_confirmation": True}]
    assert resumed["final_response"] == "Your order has been placed."


def test_confirmation_rejection_does_not_call_place_order():
    preview = FakeTool("preview_order", {"confirmation_id": "confirmation-2"})
    place = FakeTool("place_order", {"id": "order-2"})
    model = FakeModel([AIMessage(content="", tool_calls=[{"name": "preview_order", "args": {}, "id": "preview-2"}])])
    graph = build_workflow()
    invoke(graph, model, [preview, place], thread_id="reject-thread")
    result = invoke(
        graph,
        model,
        [preview, place],
        thread_id="reject-thread",
        input_value=Command(resume="no"),
    )
    assert place.calls == []
    assert result["final_response"] == "No order was placed."


def test_failed_place_order_marks_confirmation_stale():
    preview = FakeTool("preview_order", {"confirmation_id": "confirmation-3"})
    place = FakeTool("place_order", error=RuntimeError("confirmation no longer matches the cart"))
    model = _confirmation_model()
    graph = build_workflow()
    invoke(graph, model, [preview, place], thread_id="stale-thread")
    result = invoke(
        graph,
        model,
        [preview, place],
        thread_id="stale-thread",
        input_value=Command(resume="yes"),
    )
    assert result["pending_confirmation"]["status"] == "stale"
