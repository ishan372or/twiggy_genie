from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

from .config import Settings, get_settings

SERVER_NAME = "twiggy_genie"
DEFAULT_SHUTDOWN_DRAIN_SECONDS = 10.0

logger = logging.getLogger("twiggy.agent.mcp")

# Tracks in-flight MCPClient instances by object identity (never by bearer token)
# so graceful shutdown can wait for active requests and close any orphaned sessions
# without caching credentials or sharing sessions across users.
_active_clients: dict[int, tuple["MCPClient", asyncio.Event]] = {}


def _register_client(client: "MCPClient") -> asyncio.Event:
    done = asyncio.Event()
    _active_clients[id(client)] = (client, done)
    return done


def _unregister_client(client: "MCPClient") -> None:
    entry = _active_clients.pop(id(client), None)
    if entry is not None:
        entry[1].set()


def active_mcp_client_count() -> int:
    """Return the number of currently open, per-request MCP client sessions."""
    return len(_active_clients)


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
        self._owner: MCPClient | None = None

    async def aclose(self) -> None:
        if not self._closed:
            self._closed = True
            session_context = self._session_context
            self._session_context = None
            if session_context is not None:
                await session_context.__aexit__(None, None, None)
        owner = self._owner
        self._owner = None
        if owner is not None:
            await owner.aclose()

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
        self._closed = False
        self._close_lock: asyncio.Lock | None = None

    async def get_tools(self) -> MCPToolSet:
        if self._tools is not None:
            return self._tools
        if self._closed:
            raise MCPClientError("MCP client has already been closed")
        _register_client(self)
        session_context: Any | None = None
        session_entered = False
        try:
            self._client = MultiServerMCPClient(
                {SERVER_NAME: _connection_config(self._user_token, self._settings)},
                handle_tool_errors=False,
            )
            session_context = self._client.session(SERVER_NAME, auto_initialize=True)
            session = await session_context.__aenter__()
            session_entered = True
            self._session_context = session_context
            tools = await load_mcp_tools(session, handle_tool_errors=False)
        except Exception as exc:
            if session_context is not None and session_entered:
                self._session_context = None
                try:
                    await session_context.__aexit__(type(exc), exc, exc.__traceback__)
                except Exception:
                    logger.warning("Failed to close MCP session after initialization error")
            self._client = None
            _unregister_client(self)
            _raise_mcp_error(exc, self._settings.mcp_server_url)
        self._tools = MCPToolSet(tools, session_context)
        return self._tools

    async def aclose(self) -> None:
        if self._closed:
            return
        if self._close_lock is None:
            self._close_lock = asyncio.Lock()
        async with self._close_lock:
            if self._closed:
                return
            self._closed = True
            tools = self._tools
            session_context = self._session_context
            self._tools = None
            self._session_context = None
            self._client = None
            self._user_token = ""
            try:
                if tools is not None:
                    await tools.aclose()
                elif session_context is not None:
                    await session_context.__aexit__(None, None, None)
            finally:
                _unregister_client(self)

    async def __aenter__(self) -> "MCPClient":
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        await self.aclose()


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
    tools._owner = client
    return tools


@asynccontextmanager
async def mcp_tools(user_token: str, settings: Settings | None = None) -> AsyncIterator[MCPToolSet]:
    client = MCPClient(user_token, settings=settings)
    try:
        yield await client.get_tools()
    finally:
        await client.aclose()


async def close_pooled_mcp_clients(
    drain_timeout_seconds: float = DEFAULT_SHUTDOWN_DRAIN_SECONDS,
) -> int:
    """Gracefully drain and close any active or orphaned MCP client sessions.

    Waits up to ``drain_timeout_seconds`` for in-flight requests to close their
    own per-request sessions normally so active requests are not interrupted.
    Any sessions still open after the timeout (e.g. callers that used
    ``get_mcp_tools`` without calling ``aclose``) are closed explicitly.

    Returns the number of sessions that had to be closed during shutdown.
    """
    snapshot = list(_active_clients.items())
    if not snapshot:
        return 0

    logger.info(
        "Draining %d active MCP client session(s) (timeout=%.1fs)",
        len(snapshot),
        drain_timeout_seconds,
    )
    if drain_timeout_seconds > 0:
        waiters = [done.wait() for _, done in snapshot]
        try:
            await asyncio.wait_for(asyncio.gather(*waiters), timeout=drain_timeout_seconds)
        except asyncio.TimeoutError:
            pass

    remaining = [client for _, (client, done) in list(_active_clients.items()) if not done.is_set()]
    if not remaining:
        logger.info("All active MCP client sessions drained cleanly")
        return 0

    logger.warning(
        "Force-closing %d MCP client session(s) still open at shutdown",
        len(remaining),
    )
    closed_count = 0
    for client in remaining:
        try:
            await client.aclose()
            closed_count += 1
        except Exception:
            logger.exception("Error while closing MCP client session during shutdown")
    return closed_count
