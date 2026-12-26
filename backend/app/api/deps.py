from __future__ import annotations
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

try:
    from backend.app.database import get_db as _configured_get_db
except (ImportError, ModuleNotFoundError):
    from ..database import get_db as _configured_get_db

from ..models.user import User
from ..services.auth_service import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_db():
    if _configured_get_db is None:
        raise RuntimeError("backend.app.database.get_db must be supplied by the application")
    yield from _configured_get_db()


def get_current_user(
    db: Session = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    try:
        user_id = decode_access_token(credentials.credentials)
    except Exception as exc:
        from ..services.errors import ServiceError

        if isinstance(exc, ServiceError):
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
        raise HTTPException(status_code=401, detail="Invalid authentication token") from exc
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User no longer exists")
    return user
