from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models.user import User
from ..schemas.auth import AuthenticationResponse, LoginRequest, SignupRequest, UserSummary
from ..services.auth_service import create_access_token, hash_password, verify_password
from ..services.errors import ServiceError
from .deps import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthenticationResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(
        email=email,
        hashed_password=hash_password(payload.password),
        diet=payload.diet.value,
        allergens=[a.strip() for a in payload.allergens],
        default_budget=payload.default_budget,
        address=payload.address,
        city=payload.city.strip(),
    )
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered") from None
    return AuthenticationResponse(token=create_access_token(user.id), user=UserSummary.model_validate(user))


@router.post("/login", response_model=AuthenticationResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return AuthenticationResponse(token=create_access_token(user.id), user=UserSummary.model_validate(user))
