from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    database_url: str
    database_echo: bool = False
    simulator_poll_seconds: float = 5.0
    simulator_transition_seconds: float = 30.0
    order_accepted_after_seconds: float = 15.0
    order_preparing_seconds: float = 60.0
    order_out_for_delivery_seconds: float = 120.0
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _database_url(value: str) -> str:
    prefix = "sqlite:///"
    if not value.startswith(prefix):
        return value
    database_path = value[len(prefix):]
    path = Path(database_path)
    if path.is_absolute():
        return value
    return f"sqlite:///{(PROJECT_ROOT / path).resolve().as_posix()}"


def get_settings() -> Settings:
    return Settings(
        database_url=_database_url(os.getenv("DATABASE_URL", "sqlite:///./twiggy_genie.db")),
        database_echo=_as_bool(os.getenv("DATABASE_ECHO")),
        simulator_poll_seconds=float(os.getenv("SIMULATOR_POLL_SECONDS", "5")),
        simulator_transition_seconds=float(os.getenv("SIMULATOR_TRANSITION_SECONDS", "30")),
        order_accepted_after_seconds=float(os.getenv("ORDER_ACCEPTED_AFTER_SECONDS", "15")),
        order_preparing_seconds=float(os.getenv("ORDER_PREPARING_SECONDS", "60")),
        order_out_for_delivery_seconds=float(os.getenv("ORDER_OUT_FOR_DELIVERY_SECONDS", "120")),
        cors_origins=tuple(
            origin.strip()
            for origin in os.getenv(
                "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if origin.strip()
        ),
    )
