from ..models.dish import Dish
from ..models.user import User
from ..services.errors import ServiceError


def validate_allergens(dish: Dish, user: User) -> None:
    user_allergens = {str(a).strip().lower() for a in (user.allergens or []) if str(a).strip()}
    dish_allergens = {str(a).strip().lower() for a in (dish.allergens or []) if str(a).strip()}
    if user_allergens.intersection(dish_allergens):
        raise ServiceError("Dish contains an allergen in the user's profile", 422)
