from __future__ import annotations

import logging
from collections.abc import Generator

from pathlib import Path
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class Base(DeclarativeBase):
    pass


engine_kwargs: dict = {
    "echo": settings.database_echo,
    "pool_pre_ping": True,
    "pool_timeout": settings.database_pool_timeout_seconds,
    "pool_recycle": settings.database_pool_recycle_seconds,
}
if settings.database_url.startswith("sqlite"):
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_size"] = settings.database_pool_size
    engine_kwargs["max_overflow"] = settings.database_max_overflow
    engine_kwargs["connect_args"] = {"connect_timeout": settings.database_connect_timeout_seconds}
engine = create_engine(settings.database_url, **engine_kwargs)
if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _set_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    _sqlite_raw = settings.database_url.removeprefix("sqlite:///")
    _sqlite_abs = _sqlite_raw if _sqlite_raw == ":memory:" else str(Path(_sqlite_raw).resolve())
    logger.info("Using local SQLite database: %s", _sqlite_abs)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Database operation failed")
        raise
    finally:
        db.close()


def init_db() -> None:
    from . import models

    del models
    Base.metadata.create_all(bind=engine)
    _ensure_incremental_columns()


def _ensure_incremental_columns() -> None:
    """Apply only additive changes for installations without Alembic.

    ``create_all`` intentionally does not alter existing tables. Prefer
    running ``alembic upgrade head`` for production and PostgreSQL deployments;
    this small idempotent check keeps local SQLite development databases working.
    """
    if "orders" not in inspect(engine).get_table_names():
        return
    columns = {column["name"] for column in inspect(engine).get_columns("orders")}
    if "estimated_delivery_at" not in columns:
        column_type = "DATETIME" if engine.dialect.name == "sqlite" else "TIMESTAMP WITH TIME ZONE"
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE orders ADD COLUMN estimated_delivery_at {column_type}"))
