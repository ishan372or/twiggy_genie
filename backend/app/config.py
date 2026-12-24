from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    database_echo: bool = False
    simulator_poll_seconds: float = 5.0
    simulator_transition_seconds: float = 30.0


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_settings() -> Settings:
    return Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./twiggy_genie.db"),
        database_echo=_as_bool(os.getenv("DATABASE_ECHO")),
        simulator_poll_seconds=float(os.getenv("SIMULATOR_POLL_SECONDS", "5")),
        simulator_transition_seconds=float(os.getenv("SIMULATOR_TRANSITION_SECONDS", "30")),
    )
