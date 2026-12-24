from ..models.dish import Dish
from ..models.user import User
from ..services.errors import ServiceError


def dietary_preference(user: User, dish: Dish) -> None:
    diet = (user.diet or "").strip().lower()
    allowed_types = {
        "veg": {"veg"},
        "vegetarian": {"veg"},
        "jain": {"veg"},
        "eggetarian": {"veg", "egg"},
        "nonveg": {"veg", "egg", "nonveg"},
        "non-veg": {"veg", "egg", "nonveg"},
    }.get(diet)
    if allowed_types is None:
        raise ServiceError("Unsupported dietary preference", 422)
    if dish.veg_type not in allowed_types:
        raise ServiceError("Dish does not match the user's dietary preference", 422)
    if diet == "jain" and not dish.jain_friendly:
        raise ServiceError("Dish is not Jain-friendly", 422)


validate_dietary = dietary_preference
