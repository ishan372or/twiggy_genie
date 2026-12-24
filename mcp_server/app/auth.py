from __future__ import annotations

from typing import Any


class MCPAuthenticationError(ValueError):
    """Raised when an MCP request has no usable Bearer credential."""


def extract_bearer_token(ctx: Any) -> str:
    request_context = getattr(ctx, "request_context", None)
    request = getattr(request_context, "request", None)
    headers = getattr(request, "headers", None)
    authorization = headers.get("authorization") if headers is not None else None
    if not authorization:
        raise MCPAuthenticationError("Authentication required")
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise MCPAuthenticationError("A Bearer token is required")
    return token.strip()
