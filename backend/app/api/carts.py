from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..models.cart import Cart
from ..models.user import User
from ..schemas.cart import AddToCartRequest, CartItemResponse, CartResponse, CartUpdateRequest
from ..services.cart_service import add_item, get_or_create_cart, remove_item, update_item
from ..services.errors import ServiceError
from .deps import get_current_user, get_db
from .utils import http_error

router = APIRouter(prefix="/api/cart", tags=["cart"])


def _response(cart: Cart) -> CartResponse:
    restaurant_id = cart.items[0].dish.restaurant_id if cart.items else None
    items = [
        CartItemResponse(
            id=item.id,
            dish_id=item.dish_id,
            quantity=item.quantity,
            unit_price=item.unit_price,
            subtotal=item.subtotal,
            dish_name=item.dish.name if item.dish else None,
        )
        for item in cart.items
    ]
    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        restaurant_id=restaurant_id,
        items=items,
        subtotal=cart.subtotal,
        total=cart.total,
    )


@router.get("", response_model=CartResponse)
def get_cart(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _response(get_or_create_cart(db, current_user))


@router.post("/items", response_model=CartResponse)
def add_cart_item(
    payload: AddToCartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return _response(add_item(db, current_user, payload.dish_id, payload.quantity))
    except ServiceError as exc:
        raise http_error(exc) from exc


@router.put("/items/{item_id}", response_model=CartResponse)
def update_cart_item(
    item_id: str,
    payload: CartUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return _response(update_item(db, current_user, item_id, payload.quantity))
    except ServiceError as exc:
        raise http_error(exc) from exc


@router.delete("/items/{item_id}", response_model=CartResponse)
def delete_cart_item(
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return _response(remove_item(db, current_user, item_id))
    except ServiceError as exc:
        raise http_error(exc) from exc
