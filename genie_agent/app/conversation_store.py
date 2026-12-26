from __future__ import annotations

from typing import Any

import httpx

from .config import Settings, get_settings


class ConversationStoreError(RuntimeError):
    """Raised when the authenticated conversation API cannot be reached."""


class ConversationStore:
    def __init__(self, user_token: str, settings: Settings | None = None):
        token = (user_token or "").strip()
        if not token:
            raise ConversationStoreError("A user Bearer token is required")
        self._settings = settings or get_settings()
        self._headers = {"Authorization": f"Bearer {token}"}

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            async with httpx.AsyncClient(
                base_url=self._settings.backend_url,
                headers=self._headers,
                timeout=self._settings.backend_timeout_seconds,
            ) as client:
                response = await client.request(method, path, **kwargs)
                response.raise_for_status()
                return response.json() if response.content else None
        except httpx.HTTPStatusError as exc:
            raise ConversationStoreError(
                f"Conversation API returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.HTTPError as exc:
            raise ConversationStoreError("Conversation API is unavailable") from exc

    async def create(self, *, title: str, thread_id: str) -> dict[str, Any]:
        return await self._request("POST", "/api/conversations", json={"title": title, "thread_id": thread_id})

    async def get(self, conversation_id: str) -> dict[str, Any]:
        return await self._request("GET", f"/api/conversations/{conversation_id}")

    async def messages(self, conversation_id: str) -> list[dict[str, Any]]:
        return await self._request("GET", f"/api/conversations/{conversation_id}/messages")

    async def append(
        self,
        conversation_id: str,
        *,
        role: str,
        content: str,
        request_id: str | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            f"/api/conversations/{conversation_id}/messages",
            json={
                "role": role,
                "content": content,
                "request_id": request_id,
                "tool_calls": tool_calls,
                "metadata": metadata,
            },
        )
