from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from ..models.dish import Dish
from ..models.restaurant import Restaurant

CITY_CENTERS = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    # Equirectangular distance is deterministic and sufficiently accurate for city-scale delivery.
    lat = math.radians((lat1 + lat2) / 2)
    x = math.radians(lng2 - lng1) * math.cos(lat)
    y = math.radians(lat2 - lat1)
    return 6371.0 * math.sqrt(x * x + y * y)


def estimate_delivery_minutes(
    restaurant: Restaurant,
    dishes: list[Dish] | None = None,
    destination_lat: float | None = None,
    destination_lng: float | None = None,
) -> int:
    if destination_lat is None or destination_lng is None:
        destination_lat, destination_lng = CITY_CENTERS.get(restaurant.city.lower(), (restaurant.lat, restaurant.lng))
    distance = distance_km(restaurant.lat, restaurant.lng, destination_lat, destination_lng)
    prep = max((dish.prep_minutes for dish in (dishes or [])), default=0)
    prep += restaurant.base_prep_minutes
    travel = 12 + math.ceil(distance * 4)
    return prep + travel


def eta_at(minutes: int, now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current + timedelta(minutes=minutes)
