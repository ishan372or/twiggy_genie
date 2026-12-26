from __future__ import annotations

from typing import Any
from functools import lru_cache

from .config import Settings, get_settings


@lru_cache(maxsize=4)
def _create_chat_model(
    model_name: str,
    api_key: str,
    request_timeout_seconds: float,
    retry_attempts: int,
    max_output_tokens: int,
) -> Any:
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        # google-genai interprets this as total HTTP attempts, so 2 means one
        # bounded retry for transient 503/504 responses.
        temperature=None,
        timeout=request_timeout_seconds,
        max_retries=retry_attempts,
        max_tokens=max_output_tokens,
    )


def get_chat_model(settings: Settings | None = None) -> Any:
    """Create the configured chat model lazily.

    Importing the service does not require an LLM provider package; the
    dependency is loaded only when the endpoint actually handles a request.
    """
    settings = settings or get_settings()
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError as exc:
        raise RuntimeError(
            "Install langchain-google-genai and set GOOGLE_API_KEY, or inject a compatible model"
        ) from exc
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is required to create the Gemini chat model")
    return _create_chat_model(
        settings.gemini_model,
        settings.google_api_key,
        settings.gemini_request_timeout_seconds,
        settings.gemini_retry_attempts,
        settings.gemini_max_output_tokens,
    )
