from datetime import datetime, time

from ..models.restaurant import Restaurant
from ..models.user import User
from ..services.errors import ServiceError


def _parse_hours(open_hours: str) -> tuple[time, time] | None:
    try:
        opening, closing = (part.strip() for part in open_hours.split("-", 1))
        return time.fromisoformat(opening), time.fromisoformat(closing)
    except (TypeError, ValueError):
        return None


def check_restaurant_availability(
    restaurant: Restaurant,
    user: User | None = None,
    *,
    now: datetime | None = None,
) -> None:
    if not restaurant.is_open:
        raise ServiceError("Restaurant is currently closed", 409)
    if user is not None and restaurant.city.strip().lower() != user.city.strip().lower():
        raise ServiceError("Restaurant is not available in the user's city", 400)
    hours = _parse_hours(restaurant.open_hours)
    if hours is None:
        return
    current = (now or datetime.now()).time()
    opening, closing = hours
    if opening == closing:
        return
    is_open = opening <= current < closing if opening < closing else current >= opening or current < closing
    if not is_open:
        raise ServiceError("Restaurant is outside its opening hours", 409)
