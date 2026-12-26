from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..models.user import User
from ..schemas.order import (
    OrderConfirmationRequest,
    OrderPreviewResponse,
    OrderResponse,
    OrderTrackingResponse,
)
from ..services.errors import ServiceError
from ..services.order_service import cancel_order, create_order, get_order, list_orders, preview_order
from .deps import get_current_user, get_db
from .utils import http_error

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def order_preview(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return preview_order(db, current_user)
    except ServiceError as exc:
        raise http_error(exc) from exc


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: OrderConfirmationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return create_order(
            db,
            current_user,
            confirmation_id=payload.confirmation_id,
            explicit_confirmation=payload.explicit_confirmation,
        )
    except ServiceError as exc:
        raise http_error(exc) from exc


@router.get("", response_model=list[OrderResponse])
def order_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list_orders(db, current_user)


@router.get("/{order_id}", response_model=OrderResponse)
def order_detail(order_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return get_order(db, current_user, order_id)
    except ServiceError as exc:
        raise http_error(exc) from exc


@router.post("/{order_id}/cancel", response_model=OrderTrackingResponse)
def cancel(order_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        order = cancel_order(db, current_user, order_id)
        return OrderTrackingResponse(
            order_id=order.id,
            status=order.status,
            delivery_eta=order.delivery_eta,
            delivery_eta_minutes=order.delivery_eta_minutes,
            estimated_delivery_at=order.estimated_delivery_at,
        )
    except ServiceError as exc:
        raise http_error(exc) from exc
