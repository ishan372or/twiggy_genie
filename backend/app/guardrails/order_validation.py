from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from ..models.cart import Cart
from ..models.user import User
from ..services.confirmation_service import validate_confirmation
from ..services.errors import ServiceError
from .budget import validate_budget
from .cart_validation import validate_cart_contents


def validate_order_request(
    db: Session,
    user: User,
    cart: Cart,
    *,
    confirmation_id: str | None,
    explicit_confirmation: bool,
) -> tuple[Cart, object]:
    cart, restaurant = validate_cart_contents(db, cart, user)
    if not confirmation_id:
        raise ServiceError("A valid confirmation ID is required before placing an order", 422)
    validate_budget(cart, explicit_confirmation=explicit_confirmation)
    confirmation = validate_confirmation(db, confirmation_id, user, cart)
    if Decimal(confirmation.total_amount) != Decimal(cart.total):
        raise ServiceError("Confirmation does not match the current cart total", 422)
    return cart, restaurant
