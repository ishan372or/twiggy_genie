from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from ..models.cart import Cart
from ..models.user import User
from .allergen import validate_allergens
from .dietary import validate_dietary
from .restaurant_availability import check_restaurant_availability
from ..services.errors import ConflictError, ServiceError


def recalculate_totals(db: Session, cart: Cart) -> Cart:
    subtotal = Decimal("0")
    for item in cart.items:
        if item.dish is None:
            raise ServiceError("Cart contains a missing dish", 409)
        item.unit_price = Decimal(item.dish.price)
        item.subtotal = item.unit_price * item.quantity
        subtotal += item.subtotal
    cart.subtotal = subtotal
    cart.total = subtotal
    db.flush()
    return cart


def validate_cart_contents(db: Session, cart: Cart, user: User) -> tuple[Cart, object]:
    if cart.user_id != user.id:
        raise ServiceError("Cart does not belong to the authenticated user", 403)
    if not cart.items:
        raise ServiceError("Cart is empty", 422)
    first_restaurant = cart.items[0].dish.restaurant if cart.items[0].dish else None
    if first_restaurant is None:
        raise ServiceError("Cart contains a missing dish", 409)
    check_restaurant_availability(first_restaurant, user)
    for item in cart.items:
        if item.quantity < 1 or item.quantity > 99:
            raise ServiceError("Cart quantities must be between 1 and 99", 422)
        if item.dish is None or item.dish.restaurant is None:
            raise ServiceError("Cart contains a missing dish", 409)
        if item.dish.restaurant_id != first_restaurant.id:
            raise ConflictError("A cart can contain dishes from only one restaurant")
        if not item.dish.is_available:
            raise ServiceError(f"Dish '{item.dish.name}' is no longer available", 409)
        validate_dietary(user, item.dish)
        validate_allergens(item.dish, user)
    return recalculate_totals(db, cart), first_restaurant
