from ..models.restaurant import Restaurant
from ..models.user import User
from ..services.errors import ServiceError

def check_restaurant_availability(restaurant:Restaurant, user:User)->None:
    if not restaurant.is_open:
        raise ServiceError("Restaurant is currently closed", 400)
    if restaurant.city != user.city:
        raise ServiceError("Restaurant is not available in the user's city", 400)
