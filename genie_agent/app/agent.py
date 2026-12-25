from __future__ import annotations

from typing import Any

from .config import Settings, get_settings


def get_chat_model(settings: Settings | None = None) -> Any:
    """Create the configured chat model lazily.

    Importing the service does not require an LLM provider package; the
    dependency is loaded only when the endpoint actually handles a request.
    """
    settings = settings or get_settings()
    try:
        from langchain_openai import ChatOpenAI
    except ImportError as exc:
        raise RuntimeError(
            "Install langchain-openai and set OPENAI_API_KEY, or inject a compatible model"
        ) from exc
    return ChatOpenAI(model=settings.llm_model, temperature=0)
