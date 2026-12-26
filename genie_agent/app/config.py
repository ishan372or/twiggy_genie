from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    mcp_server_url: str = "http://localhost:8001/mcp"
    mcp_timeout_seconds: float = 15.0
    mcp_sse_read_timeout_seconds: float = 30.0
    gemini_model: str = "gemini-3.5-flash-lite"
    google_api_key: str | None = None
    gemini_request_timeout_seconds: float = 20.0
    gemini_retry_attempts: int = 2
    gemini_max_output_tokens: int = 1024
    gemini_max_history_messages: int = 12
    gemini_max_tool_result_chars: int = 12000
    backend_url: str = "http://localhost:8000"
    backend_timeout_seconds: float = 15.0
    agent_max_tool_rounds: int = 6
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")


def get_settings() -> Settings:
    return Settings(
        mcp_server_url=os.getenv("MCP_SERVER_URL", "http://localhost:8001/mcp").rstrip("/"),
        mcp_timeout_seconds=float(os.getenv("MCP_TIMEOUT_SECONDS", "15")),
        mcp_sse_read_timeout_seconds=float(os.getenv("MCP_SSE_READ_TIMEOUT_SECONDS", "30")),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        google_api_key=os.getenv("GOOGLE_API_KEY") or None,
        gemini_request_timeout_seconds=float(os.getenv("GEMINI_REQUEST_TIMEOUT_SECONDS", "20")),
        gemini_retry_attempts=max(1, min(2, int(os.getenv("GEMINI_RETRY_ATTEMPTS", "2")))),
        gemini_max_output_tokens=int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "1024")),
        gemini_max_history_messages=int(os.getenv("GEMINI_MAX_HISTORY_MESSAGES", "12")),
        gemini_max_tool_result_chars=int(os.getenv("GEMINI_MAX_TOOL_RESULT_CHARS", "12000")),
        backend_url=os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/"),
        backend_timeout_seconds=float(os.getenv("BACKEND_TIMEOUT_SECONDS", "15")),
        agent_max_tool_rounds=int(os.getenv("AGENT_MAX_TOOL_ROUNDS", "6")),
        cors_origins=tuple(origin.strip() for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",") if origin.strip()),
    )
