from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    backend_url: str = "http://localhost:8000"
    backend_timeout_seconds: float = 15.0
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8001


def get_settings() -> Settings:
    backend_url = os.getenv("COMMERCE_API_URL") or os.getenv("BACKEND_URL") or "http://localhost:8000"
    port = os.getenv("PORT") or os.getenv("MCP_PORT") or "8001"
    return Settings(
        backend_url=backend_url.rstrip("/"),
        backend_timeout_seconds=float(os.getenv("BACKEND_TIMEOUT_SECONDS", "15")),
        mcp_host=os.getenv("MCP_HOST", "0.0.0.0"),
        mcp_port=int(port),
    )
