from decimal import Decimal
from ..models.cart import Cart
from ..services.errors import ServiceError

RECONFORMATION_BUDGET = Decimal("2000")

def validate_budget(cart: Cart, explicit_confirmation: bool = False) -> None:
    if cart.total > RECONFORMATION_BUDGET and not explicit_confirmation:
        raise ServiceError("Cart total exceeds the reconfirmation budget", 422)
