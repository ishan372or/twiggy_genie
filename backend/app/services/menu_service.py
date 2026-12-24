from sqlalchemy import select
from sqlalchemy.orm import Session

from ..guardrails.restaurant_sanitizer import sanitize_restaurant_text
from ..models.dish import Dish
from ..models.restaurant import Restaurant
from .errors import NotFoundError
from .restaurant_service import get_restaurant


def get_menu(db: Session, restaurant_id: str, available_only: bool = True) -> list[Dish]:
    get_restaurant(db, restaurant_id)
    query = select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.name)
    if available_only:
        query = query.where(Dish.is_available.is_(True))
    return list(db.scalars(query))


def get_dish(db: Session, dish_id: str, *, require_available: bool = False) -> Dish:
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise NotFoundError("Dish not found")
    if require_available and not dish.is_available:
        raise NotFoundError("Dish is not available")
    return dish


def get_dish_with_restaurant(db: Session, dish_id: str, *, require_available: bool = False) -> tuple[Dish, Restaurant]:
    dish = get_dish(db, dish_id, require_available=require_available)
    restaurant = get_restaurant(db, dish.restaurant_id)
    return dish, restaurant


def public_dish_data(dish: Dish) -> dict:
    data = {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": sanitize_restaurant_text(dish.name),
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": dish.allergens or [],
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "is_available": dish.is_available,
        "description": sanitize_restaurant_text(dish.description),
    }
    return data
