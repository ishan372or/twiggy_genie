from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..schemas.dish import DishResponse, MenuResponse
from ..services.errors import ServiceError
from ..services.menu_service import get_dish, get_menu, public_dish_data
from .deps import get_db
from .utils import http_error

router = APIRouter(tags=["menus"])


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResponse)
def restaurant_menu(restaurant_id: str, available_only: bool = True, db: Session = Depends(get_db)):
    try:
        return MenuResponse(
            restaurant_id=restaurant_id,
            dishes=[DishResponse.model_validate(public_dish_data(dish)) for dish in get_menu(db, restaurant_id, available_only)],
        )
    except ServiceError as exc:
        raise http_error(exc) from exc


@router.get("/api/dishes/{dish_id}", response_model=DishResponse)
def dish_detail(dish_id: str, db: Session = Depends(get_db)):
    try:
        return public_dish_data(get_dish(db, dish_id))
    except ServiceError as exc:
        raise http_error(exc) from exc
