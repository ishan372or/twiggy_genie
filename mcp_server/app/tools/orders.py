from __future__ import annotations
from typing import Any
from urllib.parse import quote
from fastmcp import Context, FastMCP
from ..backend_client import get_backend_client

def register_order_tools(mcp: FastMCP) -> None:
    @mcp.tool()
    async def preview_order(ctx: Context) -> Any:
        """Preview the authenticated user's current cart and create a confirmation ID."""
        client = await get_backend_client(ctx)
        try:
            response = await client.post("/api/orders/preview")
            return response.json()
        finally:
            await client.aclose()

    @mcp.tool()
    async def place_order(
        ctx: Context,
        confirmation_id: str,
        explicit_confirmation: bool = False,
    ) -> Any:
        """Place an order using a valid confirmation ID from preview_order."""
        if not confirmation_id.strip():
            raise ValueError("confirmation_id is required")
        client = await get_backend_client(ctx)
        try:
            response = await client.post(
                "/api/orders",
                json={
                    "confirmation_id": confirmation_id,
                    "explicit_confirmation": explicit_confirmation,
                },
            )
            return response.json()
        finally:
            await client.aclose()

    @mcp.tool()
    async def track_order(ctx: Context, order_id: str) -> Any:
        """Get the authenticated user's order status."""
        if not order_id.strip():
            raise ValueError("order_id is required")
        encoded_id = quote(order_id.strip(), safe="")
        client = await get_backend_client(ctx)
        try:
            response = await client.get(f"/api/orders/{encoded_id}")
            return response.json()
        finally:
            await client.aclose()

    @mcp.tool()
    async def cancel_order(ctx: Context, order_id: str) -> Any:
        """Cancel an eligible order belonging to the authenticated user."""
        if not order_id.strip():
            raise ValueError("order_id is required")
        encoded_id = quote(order_id.strip(), safe="")
        client = await get_backend_client(ctx)
        try:
            response = await client.post(f"/api/orders/{encoded_id}/cancel")
            return response.json()
        finally:
            await client.aclose()
