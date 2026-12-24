from __future__ import annotations
from typing import Any
from fastmcp import Context, FastMCP
from ..backend_client import get_backend_client

def register_cart_tools(mcp: FastMCP) -> None:
    @mcp.tool()
    async def view_cart(ctx: Context) -> Any:
        """Get the authenticated user's cart."""
        client = await get_backend_client(ctx)
        try:
            response = await client.get("/api/cart")
            return response.json()
        finally:
            await client.aclose()

    @mcp.tool()
    async def add_to_cart(ctx: Context, dish_id: str, quantity: int = 1) -> Any:
        """Add a dish to the authenticated user's cart."""
        if not dish_id.strip():
            raise ValueError("dish_id is required")
        if quantity < 1 or quantity > 99:
            raise ValueError("quantity must be between 1 and 99")
        client = await get_backend_client(ctx)
        try:
            response = await client.post(
                "/api/cart/items",
                json={"dish_id": dish_id, "quantity": quantity},
            )
            return response.json()
        finally:
            await client.aclose()
