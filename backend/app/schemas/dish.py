from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class DishResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str = Field(pattern="^(veg|egg|nonveg)$")
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[str]
    price: Decimal = Field(ge=0)
    prep_minutes: int = Field(ge=0)
    rating: Decimal = Field(ge=0, le=5)
    is_available: bool
    description: str | None = None


class DishCreate(BaseModel):
    id: str = Field(min_length=1, max_length=20)
    restaurant_id: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=255)
    veg_type: str = Field(pattern="^(veg|egg|nonveg)$")
    jain_friendly: bool = False
    spice_level: int = Field(default=1, ge=0, le=5)
    allergens: list[str] = Field(default_factory=list, max_length=50)
    price: Decimal = Field(ge=0)
    prep_minutes: int = Field(default=0, ge=0, le=600)
    rating: Decimal = Field(default=0, ge=0, le=5)
    is_available: bool = True
    description: str | None = Field(default=None, max_length=2000)


class DishUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    jain_friendly: bool | None = None
    spice_level: int | None = Field(default=None, ge=0, le=5)
    allergens: list[str] | None = Field(default=None, max_length=50)
    price: Decimal | None = Field(default=None, ge=0)
    prep_minutes: int | None = Field(default=None, ge=0, le=600)
    rating: Decimal | None = Field(default=None, ge=0, le=5)
    is_available: bool | None = None
    description: str | None = Field(default=None, max_length=2000)


class MenuResponse(BaseModel):
    restaurant_id: str
    dishes: list[DishResponse]
