from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..models.user import User
from ..schemas.user import UserProfile, UserUpdate
from .deps import get_current_user, get_db

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=UserProfile)
def update_me(
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "diet" and value is not None:
            value = value.value
        if field == "allergens" and value is not None:
            value = [a.strip() for a in value]
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user
