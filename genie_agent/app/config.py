from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    mcp_server_url: str = "http://localhost:8001/mcp"
    mcp_timeout_seconds: float = 15.0
    mcp_sse_read_timeout_seconds: float = 30.0
    llm_model: str = "gpt-4o-mini"


def get_settings() -> Settings:
    return Settings(
        mcp_server_url=os.getenv("MCP_SERVER_URL", "http://localhost:8001/mcp").rstrip("/"),
        mcp_timeout_seconds=float(os.getenv("MCP_TIMEOUT_SECONDS", "15")),
        mcp_sse_read_timeout_seconds=float(os.getenv("MCP_SSE_READ_TIMEOUT_SECONDS", "30")),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
    )
