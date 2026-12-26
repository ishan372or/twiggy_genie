from __future__ import annotations
from typing import Any
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from .nodes import agent_node, clarification_node, confirmation_node, response_node, tool_node
from .routing import route_after_agent, route_after_confirmation, route_after_tools
from .state import GenieRuntimeContext, GenieState

def build_workflow(checkpointer: Any | None = None):
    """Compile the conversation graph.
    
    The default checkpointer is process-local. Production deployments can pass
    a persistent LangGraph checkpointer, keyed by ``configurable.thread_id``.
    """
    graph = StateGraph(GenieState, context_schema=GenieRuntimeContext)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.add_node("clarification", clarification_node)
    graph.add_node("confirmation", confirmation_node)
    graph.add_node("response", response_node)

    graph.add_edge(START, "agent")
    graph.add_conditional_edges(
        "agent",
        route_after_agent,
        {"tools": "tools", "clarification": "clarification", "response": "response"},
    )
    graph.add_conditional_edges(
        "tools",
        route_after_tools,
        {"confirmation": "confirmation", "agent": "agent", "response": "response"},
    )
    graph.add_conditional_edges(
        "confirmation",
        route_after_confirmation,
        {"tools": "tools", "response": "response"},
    )
    graph.add_edge("clarification", END)
    graph.add_edge("response", END)
    return graph.compile(checkpointer=checkpointer or InMemorySaver())
