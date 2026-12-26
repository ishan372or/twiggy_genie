from __future__ import annotations

import pytest
from langchain_core.tools import StructuredTool

from genie_agent.app.agent import get_chat_model
from genie_agent.app.config import Settings


def test_gemini_model_initializes_and_binds_tools_without_network():
    model = get_chat_model(
        Settings(gemini_model="gemini-3.5-flash-lite", google_api_key="test-key")
    )
    tool = StructuredTool.from_function(
        lambda city: city,
        name="search_restaurants",
        description="Search restaurants by city",
    )
    bound = model.bind_tools([tool])
    assert type(model).__name__ == "ChatGoogleGenerativeAI"
    assert bound is not None


def test_all_eight_mcp_tools_can_be_bound_from_discovered_schemas():
    model = get_chat_model(
        Settings(gemini_model="gemini-3.5-flash-lite", google_api_key="test-key")
    )
    tools = [
        StructuredTool.from_function(
            lambda **kwargs: kwargs,
            name=name,
            description="Twiggy Genie commerce tool",
        )
        for name in (
            "search_restaurants", "get_menu", "add_to_cart", "view_cart",
            "preview_order", "place_order", "track_order", "cancel_order",
        )
    ]
    bound = model.bind_tools(tools)
    assert bound is not None


def test_gemini_model_requires_google_api_key():
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        get_chat_model(Settings(google_api_key=None))
