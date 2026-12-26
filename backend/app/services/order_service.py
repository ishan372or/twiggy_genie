from __future__ import annotations

from decimal import Decimal
from datetime import datetime, timezone
import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.order import Order
from ..models.user import User
from .cart_service import get_or_create_cart, validate_cart
from .confirmation_service import create_confirmation
from ..guardrails.order_validation import validate_order_request
from .errors import NotFoundError, ServiceError
from ..config import get_settings
from .eta_service import estimate_delivery_minutes, eta_at


def _order_items(cart) -> list[dict]:
    return [
        {
            "dish_id": item.dish_id,
            "name": item.dish.name,
            "quantity": item.quantity,
            "unit_price": float(item.unit_price),
            "subtotal": float(item.subtotal),
        }
        for item in cart.items
    ]


def preview_order(db: Session, user: User) -> dict:
    cart, restaurant = validate_cart(db, user)
    eta_minutes = estimate_delivery_minutes(restaurant, [item.dish for item in cart.items])
    confirmation = create_confirmation(db, user, cart)
    db.commit()
    db.refresh(confirmation)
    return {
        "restaurant_id": restaurant.id,
        "items": _order_items(cart),
        "subtotal": cart.subtotal,
        "total_amount": cart.total,
        "delivery_eta_minutes": eta_minutes,
        "requires_additional_confirmation": Decimal(cart.total) > Decimal("2000"),
        "confirmation_id": confirmation.id,
        "expires_at": confirmation.expires_at,
    }


def create_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str | None = None,
    explicit_confirmation: bool = False,
) -> Order:
    cart = get_or_create_cart(db, user)
    cart, restaurant = validate_order_request(
        db,
        user,
        cart,
        confirmation_id=confirmation_id,
        explicit_confirmation=explicit_confirmation,
    )
    eta_minutes = estimate_delivery_minutes(restaurant, [item.dish for item in cart.items])
    settings = get_settings()
    now = datetime.now(timezone.utc)
    lifecycle_seconds = (
        settings.order_accepted_after_seconds
        + settings.order_preparing_seconds
        + settings.order_out_for_delivery_seconds
    )
    estimated_delivery_at = eta_at(max(1, math.ceil(lifecycle_seconds / 60)), now=now)
    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        order_items=_order_items(cart),
        total_amount=cart.total,
        delivery_eta=estimated_delivery_at,
        delivery_eta_minutes=max(1, math.ceil(lifecycle_seconds / 60)),
        estimated_delivery_at=estimated_delivery_at,
        status="placed",
    )
    db.add(order)
    for item in list(cart.items):
        db.delete(item)
    cart.subtotal = 0
    cart.total = 0
    db.flush()
    from .confirmation_service import invalidate_user_confirmations
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(order)
    return order


def list_orders(db: Session, user: User) -> list[Order]:
    return list(db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())))


def get_order(db: Session, user: User, order_id: str) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id, Order.user_id == user.id))
    if order is None:
        raise NotFoundError("Order not found")
    return order


def cancel_order(db: Session, user: User, order_id: str) -> Order:
    order = get_order(db, user, order_id)
    if order.status not in {"pending", "placed", "accepted", "confirmed", "preparing"}:
        raise ServiceError("Order can no longer be cancelled", 409)
    order.status = "cancelled"
    db.commit()
    db.refresh(order)
    return order
