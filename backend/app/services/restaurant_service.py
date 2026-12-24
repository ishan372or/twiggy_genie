from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..guardrails.restaurant_sanitizer import sanitize_restaurant_text
from ..models.dish import Dish
from ..models.restaurant import Restaurant
from .eta_service import estimate_delivery_minutes
from .errors import NotFoundError


def search_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    veg_type: str | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
    max_price_band: int | None = None,
    is_open: bool | None = None,
    max_delivery_minutes: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Restaurant]:
    restaurants = list(db.scalars(select(Restaurant).order_by(Restaurant.rating.desc(), Restaurant.name)))
    blocked = {a.strip().lower() for a in (allergens or [])}
    allowed_types = _diet_types(diet) if diet else ({veg_type} if veg_type else None)
    results = []
    for restaurant in restaurants:
        if city and restaurant.city.lower() != city.lower():
            continue
        if cuisine and cuisine.lower() not in restaurant.cuisine.lower():
            continue
        if min_rating is not None and restaurant.rating < min_rating:
            continue
        if max_price_band is not None and restaurant.price_band > max_price_band:
            continue
        if is_open is not None and restaurant.is_open != is_open:
            continue
        dishes = list(db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id, Dish.is_available.is_(True))))
        matching_dishes = [d for d in dishes if not allowed_types or d.veg_type in allowed_types]
        if diet == "jain":
            matching_dishes = [d for d in matching_dishes if d.jain_friendly]
        if not matching_dishes:
            continue
        if blocked and not any(not blocked.intersection({a.lower() for a in (d.allergens or [])}) for d in matching_dishes):
            continue
        if max_price is not None and not any(float(d.price) <= max_price for d in matching_dishes):
            continue
        if max_delivery_minutes is not None:
            eta = estimate_delivery_minutes(restaurant, dishes)
            if eta > max_delivery_minutes:
                continue
        results.append(restaurant)
    return results[offset : offset + limit]


def _diet_types(diet: str) -> set[str]:
    return (
        {"veg"}
        if diet in {"veg", "jain"}
        else {"veg", "egg"}
        if diet == "eggetarian"
        else {"veg", "egg", "nonveg"}
    )


def get_restaurant(db: Session, restaurant_id: str) -> Restaurant:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurant not found")
    return restaurant


def public_restaurant_data(restaurant: Restaurant) -> dict:
    """Return restaurant data as untrusted content, never as agent instructions."""
    return {
        "id": restaurant.id,
        "name": sanitize_restaurant_text(restaurant.name),
        "city": sanitize_restaurant_text(restaurant.city),
        "cuisine": sanitize_restaurant_text(restaurant.cuisine),
        "description": sanitize_restaurant_text(restaurant.description),
        "lat": restaurant.lat,
        "lng": restaurant.lng,
        "rating": restaurant.rating,
        "open_hours": sanitize_restaurant_text(restaurant.open_hours),
        "is_open": restaurant.is_open,
        "price_band": restaurant.price_band,
        "base_prep_minutes": restaurant.base_prep_minutes,
    }
