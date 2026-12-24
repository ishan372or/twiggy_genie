from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..guardrails.allergen import validate_allergens
from ..guardrails.cart_validation import recalculate_totals, validate_cart_contents
from ..guardrails.dietary import validate_dietary
from ..guardrails.restaurant_availability import check_restaurant_availability
from ..models.cart import Cart, CartItem
from ..models.dish import Dish
from ..models.user import User
from .confirmation_service import invalidate_user_confirmations
from .errors import ConflictError, NotFoundError, ServiceError
from .menu_service import get_dish_with_restaurant


def get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
    if cart is None:
        cart = Cart(user_id=user.id, subtotal=0, total=0)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def _check_diet_and_allergens(user: User, dish: Dish) -> None:
    validate_dietary(user, dish)
    validate_allergens(dish, user)


def recalculate_cart(db: Session, cart: Cart) -> Cart:
    return recalculate_totals(db, cart)


def add_item(db: Session, user: User, dish_id: str, quantity: int) -> Cart:
    cart = get_or_create_cart(db, user)
    dish, restaurant = get_dish_with_restaurant(db, dish_id, require_available=True)
    check_restaurant_availability(restaurant, user)
    _check_diet_and_allergens(user, dish)
    if cart.items and cart.items[0].dish.restaurant_id != dish.restaurant_id:
        raise ConflictError("A cart can contain dishes from only one restaurant")
    item = next((existing for existing in cart.items if existing.dish_id == dish.id), None)
    if item is None:
        item = CartItem(cart=cart, dish_id=dish.id, quantity=quantity, unit_price=dish.price)
        db.add(item)
    else:
        if item.quantity + quantity > 99:
            raise ServiceError("Maximum quantity per dish is 99", 422)
        item.quantity += quantity
    db.flush()
    recalculate_cart(db, cart)
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return cart


def update_item(db: Session, user: User, item_id: str, quantity: int) -> Cart:
    cart = get_or_create_cart(db, user)
    item = next((item for item in cart.items if item.id == item_id), None)
    if item is None:
        raise NotFoundError("Cart item not found")
    item.quantity = quantity
    recalculate_cart(db, cart)
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return cart


def remove_item(db: Session, user: User, item_id: str) -> Cart:
    cart = get_or_create_cart(db, user)
    item = next((item for item in cart.items if item.id == item_id), None)
    if item is None:
        raise NotFoundError("Cart item not found")
    db.delete(item)
    db.flush()
    recalculate_cart(db, cart)
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return cart


def validate_cart(db: Session, user: User) -> tuple[Cart, object]:
    cart = get_or_create_cart(db, user)
    return validate_cart_contents(db, cart, user)
