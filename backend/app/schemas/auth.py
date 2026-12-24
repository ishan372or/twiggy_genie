from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Diet(str, Enum):
    veg = "veg"
    jain = "jain"
    eggetarian = "eggetarian"
    nonveg = "nonveg"


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    diet: Diet = Diet.veg
    allergens: list[str] = Field(default_factory=list, max_length=50)
    default_budget: int | None = Field(default=None, ge=0, le=1_000_000)
    address: str | None = Field(default=None, max_length=500)
    city: str = Field(min_length=1, max_length=100)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=50)
    city: str = Field(min_length=1, max_length=100)
    budget: int | None = Field(default=None, ge=0, le=1_000_000)


class TokenResponse(BaseModel):
    token: str
    token_type: str = "bearer"


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    diet: Diet
    allergens: list[str]
    city: str


class AuthenticationResponse(TokenResponse):
    user: UserSummary
