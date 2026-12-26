from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class OrderStatus(str, Enum):
    pending = "pending"
    placed = "placed"
    accepted = "accepted"
    confirmed = "confirmed"
    preparing = "preparing"
    out_for_delivery = "out_for_delivery"
    delivered = "delivered"
    cancelled = "cancelled"


class OrderItemSchema(BaseModel):
    dish_id: str
    name: str
    quantity: int = Field(ge=1)
    unit_price: Decimal = Field(ge=0)
    subtotal: Decimal = Field(ge=0)


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    restaurant_id: str
    order_items: list[OrderItemSchema]
    total_amount: Decimal
    delivery_eta: datetime | None
    delivery_eta_minutes: int | None
    estimated_delivery_at: datetime | None
    status: OrderStatus
    created_at: datetime
    updated_at: datetime


class OrderPreviewResponse(BaseModel):
    restaurant_id: str
    items: list[OrderItemSchema]
    subtotal: Decimal
    total_amount: Decimal
    delivery_eta_minutes: int
    requires_additional_confirmation: bool
    confirmation_id: str
    expires_at: datetime


class OrderConfirmationRequest(BaseModel):
    confirmation_id: str | None = Field(default=None, min_length=1, max_length=36)
    explicit_confirmation: bool = False


class OrderTrackingResponse(BaseModel):
    order_id: str
    status: OrderStatus
    delivery_eta: datetime | None
    delivery_eta_minutes: int | None
    estimated_delivery_at: datetime | None
