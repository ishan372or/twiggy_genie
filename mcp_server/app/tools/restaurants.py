from __future__ import annotations
from typing import Any
from urllib.parse import quote
from fastmcp import Context, FastMCP
from ..backend_client import get_backend_client

def register_restaurant_tools(mcp: FastMCP) -> None:
    @mcp.tool()
    async def search_restaurants(
        ctx: Context,
        city: str | None = None,
        cuisine: str | None = None,
        veg_type: str | None = None,
        diet: str | None = None,
        allergens: list[str] | None = None,
        min_rating: float | None = None,
        max_price: int | None = None,
        max_price_band: int | None = None,
        is_open: bool | None = None,
        max_delivery_minutes: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Any:
        """Search restaurants using backend-supported filters."""
        client = await get_backend_client(ctx)
        try:
            response = await client.get(
                "/api/restaurants",
                params={
                    "city": city,
                    "cuisine": cuisine,
                    "veg_type": veg_type,
                    "diet": diet,
                    "allergens": allergens,
                    "min_rating": min_rating,
                    "max_price": max_price,
                    "max_price_band": max_price_band,
                    "is_open": is_open,
                    "max_delivery_minutes": max_delivery_minutes,
                    "limit": limit,
                    "offset": offset,
                },
            )
            return response.json()
        finally:
            await client.aclose()

    @mcp.tool()
    async def get_menu(ctx: Context, restaurant_id: str, available_only: bool = True) -> Any:
        """Get a restaurant's menu from the backend."""
        if not restaurant_id.strip():
            raise ValueError("restaurant_id is required")
        encoded_id = quote(restaurant_id.strip(), safe="")
        client = await get_backend_client(ctx)
        try:
            response = await client.get(
                f"/api/restaurants/{encoded_id}/menu",
                params={"available_only": available_only},
            )
            return response.json()
        finally:
            await client.aclose()
