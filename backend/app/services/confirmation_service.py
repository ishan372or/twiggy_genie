from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.cart import Cart
from ..models.confirmation import Confirmation
from ..models.user import User
from .errors import UnauthorizedError


def create_confirmation(db: Session, user: User, cart: Cart, *, ttl_minutes: int = 10) -> Confirmation:
    confirmation = Confirmation(
        user_id=user.id,
        cart_snapshot=cart_snapshot(cart),
        total_amount=Decimal(cart.total),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes),
    )
    db.add(confirmation)
    db.flush()
    return confirmation


def cart_snapshot(cart: Cart) -> dict:
    return {
        "cart_id": cart.id,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish.name,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price),
                "subtotal": float(item.subtotal),
            }
            for item in cart.items
        ],
        "subtotal": float(cart.subtotal),
        "total": float(cart.total),
    }


def validate_confirmation(db: Session, confirmation_id: str, user: User, cart: Cart) -> Confirmation:
    confirmation = db.scalar(
        select(Confirmation)
        .where(Confirmation.id == confirmation_id, Confirmation.user_id == user.id)
        .with_for_update()
    )
    if confirmation is None:
        raise UnauthorizedError("Confirmation does not belong to this user")
    now = datetime.now(timezone.utc)
    expires = confirmation.expires_at
    if confirmation.used or (expires.replace(tzinfo=timezone.utc) if expires.tzinfo is None else expires) <= now:
        raise UnauthorizedError("Confirmation is expired or already used")
    current_snapshot = cart_snapshot(cart)
    if confirmation.cart_snapshot != current_snapshot:
        raise UnauthorizedError("Confirmation no longer matches the cart")
    confirmation.used = True
    return confirmation


def invalidate_user_confirmations(db: Session, user_id: str) -> None:
    confirmations = db.scalars(
        select(Confirmation).where(Confirmation.user_id == user_id, Confirmation.used.is_(False))
    )
    for confirmation in confirmations:
        confirmation.expires_at = datetime.now(timezone.utc)
