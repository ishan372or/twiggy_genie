from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
VegType = Literal["veg", "egg", "nonveg"]


class SearchRestaurantsInput(BaseModel):
    city: str | None = Field(default=None, max_length=100)
    cuisine: str | None = Field(default=None, max_length=100)
    veg_type: VegType | None = None
    diet: Diet | None = None
    allergens: list[str] = Field(default_factory=list, max_length=50)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_price: int | None = Field(default=None, ge=0)
    max_price_band: int | None = Field(default=None, ge=1, le=4)
    is_open: bool | None = None
    max_delivery_minutes: int | None = Field(default=None, ge=1, le=240)
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class GetMenuInput(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=20)


class AddToCartInput(BaseModel):
    dish_id: str = Field(min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=99)


class PlaceOrderInput(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=36)
    explicit_confirmation: bool = False


class TrackOrderInput(BaseModel):
    order_id: str = Field(min_length=1, max_length=36)


class CancelOrderInput(TrackOrderInput):
    pass


class RestaurantOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class MenuDishOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    restaurant_id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str]
    price: Decimal = Field(ge=0)
    prep_minutes: int = Field(ge=0)
    rating: Decimal = Field(ge=0, le=5)
    is_available: bool


class CartOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    user_id: str
    restaurant_id: str | None
    items: list[dict[str, Any]]
    subtotal: Decimal
    total: Decimal


class OrderOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    user_id: str
    restaurant_id: str
    order_items: list[dict[str, Any]]
    total_amount: Decimal
    delivery_eta: str | None
    delivery_eta_minutes: int | None
    status: str
