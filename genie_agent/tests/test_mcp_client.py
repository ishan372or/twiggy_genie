from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from genie_agent.app import mcp_client
from genie_agent.app.config import Settings


def run(coro):
    return asyncio.run(coro)


def test_connection_uses_streamable_http_and_user_header():
    config = mcp_client._connection_config(
        "user-token", Settings(mcp_server_url="http://localhost:8001/mcp")
    )
    assert config["transport"] == "streamable_http"
    assert config["url"] == "http://localhost:8001/mcp"
    assert config["headers"] == {"Authorization": "Bearer user-token"}


def test_missing_token_is_rejected():
    with pytest.raises(mcp_client.MCPAuthenticationError):
        mcp_client._connection_config("", Settings())


def test_tools_are_discovered_and_can_bind_to_a_model(monkeypatch):
    captured = {}

    class FakeSessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def __init__(self, connections, **kwargs):
            captured["connections"] = connections

        def session(self, name, auto_initialize=True):
            assert name == mcp_client.SERVER_NAME
            return FakeSessionContext()

    async def fake_load_tools(session, **kwargs):
        return ["search_restaurants", "get_menu", "add_to_cart", "view_cart"]

    monkeypatch.setattr(mcp_client, "MultiServerMCPClient", FakeClient)
    monkeypatch.setattr(mcp_client, "load_mcp_tools", fake_load_tools)

    tools = run(mcp_client.get_mcp_tools("token-a"))
    try:
        assert list(tools) == ["search_restaurants", "get_menu", "add_to_cart", "view_cart"]
        assert captured["connections"][mcp_client.SERVER_NAME]["headers"] == {
            "Authorization": "Bearer token-a"
        }

        class FakeModel:
            def bind_tools(self, discovered):
                self.discovered = discovered
                return self

        model = FakeModel().bind_tools(tools)
        assert model.discovered is tools
    finally:
        run(tools.aclose())


def test_two_clients_keep_tokens_isolated(monkeypatch):
    headers = []

    class FakeSessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def __init__(self, connections, **kwargs):
            headers.append(connections[mcp_client.SERVER_NAME]["headers"])

        def session(self, *args, **kwargs):
            return FakeSessionContext()

    async def fake_load_tools(session, **kwargs):
        return []

    monkeypatch.setattr(mcp_client, "MultiServerMCPClient", FakeClient)
    monkeypatch.setattr(mcp_client, "load_mcp_tools", fake_load_tools)

    async def scenario():
        first = await mcp_client.get_mcp_tools("token-one")
        second = await mcp_client.get_mcp_tools("token-two")
        await first.aclose()
        await second.aclose()

    run(scenario())
    assert headers == [
        {"Authorization": "Bearer token-one"},
        {"Authorization": "Bearer token-two"},
    ]


def test_connection_failure_is_wrapped(monkeypatch):
    class FakeClient:
        def __init__(self, connections, **kwargs):
            pass

        def session(self, *args, **kwargs):
            raise ConnectionError("server unavailable")

    monkeypatch.setattr(mcp_client, "MultiServerMCPClient", FakeClient)
    with pytest.raises(mcp_client.MCPConnectionError):
        run(mcp_client.get_mcp_tools("token"))


def test_invalid_token_is_reported_as_authentication_failure(monkeypatch):
    class FakeUnauthorizedError(Exception):
        response = SimpleNamespace(status_code=401)

    class FakeClient:
        def __init__(self, connections, **kwargs):
            pass

        def session(self, *args, **kwargs):
            raise FakeUnauthorizedError("unauthorized")

    monkeypatch.setattr(mcp_client, "MultiServerMCPClient", FakeClient)
    with pytest.raises(mcp_client.MCPAuthenticationError):
        run(mcp_client.get_mcp_tools("invalid-token"))
