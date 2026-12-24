from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import httpx

from .auth import extract_bearer_token
from .config import Settings, get_settings


class BackendAPIError(RuntimeError):
    def __init__(self, status_code: int, detail: Any):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"Backend request failed with HTTP {status_code}: {detail}")


class BackendUnavailableError(RuntimeError):
    pass


class BackendClient:
    def __init__(self, token: str, settings: Settings | None = None):
        settings = settings or get_settings()
        self._client = httpx.AsyncClient(
            base_url=settings.backend_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=settings.backend_timeout_seconds,
        )

    async def __aenter__(self) -> "BackendClient":
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.TimeoutException as exc:
            raise BackendUnavailableError("Backend request timed out") from exc
        except httpx.RequestError as exc:
            raise BackendUnavailableError("Backend is unavailable") from exc
        if response.is_error:
            try:
                detail = response.json()
            except ValueError:
                detail = response.text or response.reason_phrase
            raise BackendAPIError(response.status_code, detail)
        return response

    async def get(self, path: str, *, params: Mapping[str, Any] | None = None) -> Any:
        return await self.request("GET", path, params=_clean_params(params))

    async def post(self, path: str, *, json: Any = None, params: Mapping[str, Any] | None = None) -> Any:
        return await self.request("POST", path, json=json, params=_clean_params(params))

    async def put(self, path: str, *, json: Any = None, params: Mapping[str, Any] | None = None) -> Any:
        return await self.request("PUT", path, json=json, params=_clean_params(params))

    async def patch(self, path: str, *, json: Any = None, params: Mapping[str, Any] | None = None) -> Any:
        return await self.request("PATCH", path, json=json, params=_clean_params(params))

    async def delete(self, path: str, *, params: Mapping[str, Any] | None = None) -> Any:
        return await self.request("DELETE", path, params=_clean_params(params))


def _clean_params(params: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if params is None:
        return None
    return {key: value for key, value in params.items() if value is not None}


async def get_backend_client(ctx: Any) -> BackendClient:
    return BackendClient(extract_bearer_token(ctx))
