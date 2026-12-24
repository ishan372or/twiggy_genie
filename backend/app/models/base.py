from datetime import datetime

from sqlalchemy import Column, DateTime

try:
    from backend.app.database import Base  # type: ignore
except ModuleNotFoundError:
    try:
        from app.database import Base  # type: ignore
    except ModuleNotFoundError:
        from sqlalchemy.orm import DeclarativeBase

        class Base(DeclarativeBase):
            pass


class TimestampMixin:
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
