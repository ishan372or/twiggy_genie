from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class AddToCartRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=99)


class CartUpdateRequest(BaseModel):
    quantity: int = Field(ge=1, le=99)


class CartItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dish_id: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    dish_name: str | None = None


class CartResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    restaurant_id: str | None = None
    items: list[CartItemResponse]
    subtotal: Decimal
    total: Decimal
