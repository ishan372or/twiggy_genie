from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
import logging
import asyncio
import hashlib
from time import perf_counter

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

from .config import Settings, get_settings

SERVER_NAME = "twiggy_genie"
logger = logging.getLogger("twiggy.agent.mcp")


class MCPClientError(RuntimeError):
    """Base error for MCP connection and tool-discovery failures."""


class MCPAuthenticationError(MCPClientError):
    """Raised when an agent execution has no usable user token."""


class MCPConnectionError(MCPClientError):
    """Raised when the MCP server cannot be initialized or queried."""


def _raise_mcp_error(exc: Exception, server_url: str) -> None:
    """Translate common HTTP authentication failures without exposing a token."""
    response = getattr(exc, "response", None)
    status_code = getattr(response, "status_code", None)
    if status_code in {401, 403}:
        raise MCPAuthenticationError(
            "The MCP server rejected the supplied Bearer token"
        ) from exc
    raise MCPConnectionError(f"Could not connect to MCP server at {server_url}") from exc


def _require_token(user_token: str) -> str:
    token = (user_token or "").strip()
    if not token:
        raise MCPAuthenticationError("A user Bearer token is required")
    return token


def _connection_config(user_token: str, settings: Settings) -> dict[str, Any]:
    return {
        "transport": "streamable_http",
        "url": settings.mcp_server_url,
        "headers": {"Authorization": f"Bearer {_require_token(user_token)}"},
        "timeout": settings.mcp_timeout_seconds,
        "sse_read_timeout": settings.mcp_sse_read_timeout_seconds,
    }


class MCPToolSet(list[BaseTool]):
    """LangChain tools backed by one per-user, reusable MCP session.

    The session must remain open while an agent can call the tools. Use the
    async context manager returned by ``mcp_tools`` when possible.
    """

    def __init__(self, tools: list[BaseTool], session_context: Any):
        super().__init__(tools)
        self._session_context = session_context
        self._closed = False

    async def aclose(self) -> None:
        if not self._closed:
            self._closed = True
            await self._session_context.__aexit__(None, None, None)

    async def __aenter__(self) -> "MCPToolSet":
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        await self.aclose()


class MCPClient:
    """Owns one authenticated MCP session for one agent execution."""

    def __init__(self, user_token: str, settings: Settings | None = None):
        self._settings = settings or get_settings()
        self._user_token = _require_token(user_token)
        self._client: MultiServerMCPClient | None = None
        self._session_context: Any | None = None
        self._tools: MCPToolSet | None = None

    async def get_tools(self) -> MCPToolSet:
        if self._tools is not None:
            return self._tools
        session_context: Any | None = None
        session_entered = False
        started = perf_counter()
        try:
            self._client = MultiServerMCPClient(
                {SERVER_NAME: _connection_config(self._user_token, self._settings)},
                handle_tool_errors=False,
            )
            session_context = self._client.session(SERVER_NAME, auto_initialize=True)
            session = await session_context.__aenter__()
            session_entered = True
            tools = await load_mcp_tools(session, handle_tool_errors=False)
        except Exception as exc:
            if session_context is not None and session_entered:
                await session_context.__aexit__(type(exc), exc, exc.__traceback__)
            _raise_mcp_error(exc, self._settings.mcp_server_url)
        self._session_context = session_context
        self._tools = MCPToolSet(tools, session_context)
        logger.info("MCP tool discovery completed in %.3fs (%d tools)", perf_counter() - started, len(tools))
        return self._tools

    async def aclose(self) -> None:
        if self._tools is not None:
            await self._tools.aclose()
            self._tools = None
            self._session_context = None
            self._client = None

    async def __aenter__(self) -> "MCPClient":
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        await self.aclose()


class MCPClientPool:
    """Process-local pool keyed by a one-way token fingerprint.

    A client owns its bearer token and tools; the pool never uses one mutable
    global token. Entries are only reused for the same token fingerprint and
    are closed explicitly during agent shutdown.
    """

    def __init__(self):
        self._entries: dict[str, tuple[MCPClient, float]] = {}
        self._lock = asyncio.Lock()
        self._key_locks: dict[str, asyncio.Lock] = {}

    async def get_tools(self, user_token: str, settings: Settings | None = None) -> MCPToolSet:
        token = _require_token(user_token)
        settings = settings or get_settings()
        key = hashlib.sha256(f"{settings.mcp_server_url}:{token}".encode()).hexdigest()
        async with self._lock:
            key_lock = self._key_locks.setdefault(key, asyncio.Lock())
        async with key_lock:
            entry = self._entries.get(key)
            if entry is None:
                client = MCPClient(token, settings=settings)
                tools = await client.get_tools()
            else:
                client = entry[0]
                tools = await client.get_tools()
            self._entries[key] = (client, perf_counter())
            return tools

    async def aclose(self) -> None:
        async with self._lock:
            entries = list(self._entries.values())
            self._entries.clear()
            self._key_locks.clear()
        for client, _ in entries:
            await client.aclose()


_mcp_pool = MCPClientPool()


async def get_pooled_mcp_tools(user_token: str, settings: Settings | None = None) -> MCPToolSet:
    return await _mcp_pool.get_tools(user_token, settings=settings)


async def close_pooled_mcp_clients() -> None:
    await _mcp_pool.aclose()


async def get_mcp_tools(user_token: str, settings: Settings | None = None) -> MCPToolSet:
    """Discover tools for one user and keep their MCP session reusable.

    The returned list subclass is directly usable with ``model.bind_tools``.
    Call ``await tools.aclose()`` after the agent execution, or use
    ``async with mcp_tools(user_token) as tools``.
    """
    client = MCPClient(user_token, settings=settings)
    try:
        tools = await client.get_tools()
    except Exception:
        await client.aclose()
        raise
    tools._owner = client  # type: ignore[attr-defined]
    return tools


@asynccontextmanager
async def mcp_tools(user_token: str, settings: Settings | None = None) -> AsyncIterator[MCPToolSet]:
    started = perf_counter()
    client = MCPClient(user_token, settings=settings)
    try:
        tools = await client.get_tools()
        logger.debug("MCP session ready in %.3fs", perf_counter() - started)
        yield tools
    finally:
        await client.aclose()
