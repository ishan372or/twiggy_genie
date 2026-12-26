import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from ..config import get_settings
from ..models.user import User
from ..schemas.auth import EvalTokenRequest, TokenResponse
from ..services.auth_service import create_access_token, hash_password
from .deps import get_db

router = APIRouter(prefix="/api/eval", tags=["evaluation"])

@router.post("/token", response_model=TokenResponse)
def evaluation_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    if not get_settings().eval_endpoints_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    user = User(
        email=f"eval-{uuid.uuid4()}@twiggy.local",
        hashed_password=hash_password(uuid.uuid4().hex),
        diet=payload.diet.value,
        allergens=[a.strip() for a in payload.allergens],
        city=payload.city.strip(),
        default_budget=payload.budget,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(token=create_access_token(user.id))
