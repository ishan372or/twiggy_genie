from pydantic import BaseModel, ConfigDict, Field

from .auth import Diet


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    diet: Diet = Diet.veg
    allergens: list[str] = Field(default_factory=list, max_length=50)
    default_budget: int | None = Field(default=None, ge=0, le=1_000_000)
    address: str | None = Field(default=None, max_length=500)
    city: str = Field(min_length=1, max_length=100)


class UserUpdate(BaseModel):
    diet: Diet | None = None
    allergens: list[str] | None = Field(default=None, max_length=50)
    default_budget: int | None = Field(default=None, ge=0, le=1_000_000)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, min_length=1, max_length=100)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    diet: Diet
    allergens: list[str]
    default_budget: int | None
    address: str | None
    city: str


class UserProfile(UserResponse):
    pass
