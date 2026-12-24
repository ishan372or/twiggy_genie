from pydantic import BaseModel, ConfigDict, Field


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class RestaurantDetails(RestaurantResponse):
    base_prep_minutes: int = Field(ge=0)
    menu_count: int = Field(default=0, ge=0)


class RestaurantSearchFilters(BaseModel):
    city: str | None = Field(default=None, max_length=100)
    cuisine: str | None = Field(default=None, max_length=100)
    veg_type: str | None = Field(default=None, pattern="^(veg|egg|nonveg)$")
    diet: str | None = Field(default=None, pattern="^(veg|jain|eggetarian|nonveg)$")
    allergens: list[str] = Field(default_factory=list, max_length=50)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_price: int | None = Field(default=None, ge=0)
    max_price_band: int | None = Field(default=None, ge=1, le=4)
    is_open: bool | None = None
    max_delivery_minutes: int | None = Field(default=None, ge=1, le=240)
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
