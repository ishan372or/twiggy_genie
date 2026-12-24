from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..models.restaurant import Restaurant
from ..schemas.restaurant import RestaurantDetails, RestaurantResponse
from ..services.restaurant_service import get_restaurant, search_restaurants
from ..services.errors import ServiceError
from .deps import get_db
from .utils import http_error

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])

@router.get("", response_model=list[RestaurantResponse])
def restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = Query(default=None, pattern="^(veg|egg|nonveg)$"),
    diet: str | None = Query(default=None, pattern="^(veg|jain|eggetarian|nonveg)$"),
    allergens: list[str] | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, ge=0),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    is_open: bool | None = None,
    max_delivery_minutes: int | None = Query(default=None, ge=1, le=240),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    try:
        return search_restaurants(
            db,
            city=city,
            cuisine=cuisine,
            veg_type=veg_type,
            diet=diet,
            allergens=allergens,
            min_rating=min_rating,
            max_price=max_price,
            max_price_band=max_price_band,
            is_open=is_open,
            max_delivery_minutes=max_delivery_minutes,
            limit=limit,
            offset=offset,
        )
    except ServiceError as exc:
        raise http_error(exc) from exc


@router.get("/{restaurant_id}", response_model=RestaurantDetails)
def restaurant_detail(restaurant_id: str, db: Session = Depends(get_db)):
    try:
        restaurant = get_restaurant(db, restaurant_id)
        return RestaurantDetails.model_validate(
            {**{column.name: getattr(restaurant, column.name) for column in Restaurant.__table__.columns},
             "menu_count": len(restaurant.dishes)}
        )
    except ServiceError as exc:
        raise http_error(exc) from exc
