from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)

DEFAULT_LOCAL_SQLITE_PATH = (PROJECT_ROOT / "twiggy_local.db").resolve()
DEFAULT_LOCAL_DATABASE_URL = f"sqlite:///{DEFAULT_LOCAL_SQLITE_PATH.as_posix()}"
DISALLOWED_LEGACY_SQLITE_NAMES = frozenset({"twiggy_genie.db"})

DEV_JWT_SECRET = "twiggy-genie-development-secret"
MIN_PRODUCTION_JWT_SECRET_LENGTH = 32
_INSECURE_JWT_SECRETS = frozenset(
    {
        DEV_JWT_SECRET,
        "local-dev-change-me-jwt-secret",
        "changeme",
        "change-me",
        "secret",
        "dev-secret",
        "<replace-with-a-long-random-secret>",
    }
)


@dataclass(frozen=True)
class Settings:
    database_url: str
    environment: str = "development"
    port: int = 8000
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    jwt_expiry_seconds: int = 86_400
    database_echo: bool = False
    database_pool_size: int = 5
    database_max_overflow: int = 10
    database_pool_timeout_seconds: float = 30.0
    database_pool_recycle_seconds: int = 1800
    database_connect_timeout_seconds: float = 10.0
    database_ssl_mode: str | None = None
    auto_init_db: bool = True
    eval_endpoints_enabled: bool = True
    order_simulator_enabled: bool = True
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


def _validate_jwt_secret(secret: str, environment: str) -> str | None:
    normalized = secret.strip()
    if environment == "production":
        if not normalized:
            raise RuntimeError(
                "JWT_SECRET_KEY (or TWIGGY_TOKEN_SECRET / SECRET_KEY) must be configured in production"
            )
        if (
            len(normalized) < MIN_PRODUCTION_JWT_SECRET_LENGTH
            or normalized.lower() in _INSECURE_JWT_SECRETS
            or (normalized.startswith("<") and normalized.endswith(">"))
        ):
            raise RuntimeError(
                f"JWT_SECRET_KEY is insecure: production secret must be at least "
                f"{MIN_PRODUCTION_JWT_SECRET_LENGTH} characters and not a placeholder or default value"
            )
    return normalized or None


def _database_url(value: str, environment: str = "development") -> str:
    if value.startswith("postgres://"):
        value = "postgresql+psycopg://" + value[len("postgres://") :]
    elif value.startswith("postgresql://"):
        value = "postgresql+psycopg://" + value[len("postgresql://") :]
    if value.startswith("postgresql+psycopg://"):
        ssl_mode = os.getenv("DB_SSL_MODE") or ("require" if environment == "production" else None)
        if ssl_mode and "sslmode=" not in value:
            parts = urlsplit(value)
            query = dict(parse_qsl(parts.query, keep_blank_values=True))
            query["sslmode"] = ssl_mode
            value = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
        return value
    prefix = "sqlite:///"
    if not value.startswith(prefix):
        return value
    database_path = value[len(prefix) :]
    if not database_path or database_path == ":memory:":
        return value
    path = Path(database_path)
    resolved = path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()
    if resolved.name.lower() in DISALLOWED_LEGACY_SQLITE_NAMES:
        raise RuntimeError(
            f"Legacy SQLite database filename '{resolved.name}' is disallowed. "
            f"Use '{DEFAULT_LOCAL_SQLITE_PATH.as_posix()}' (DATABASE_URL=sqlite:///./twiggy_local.db)."
        )
    return f"sqlite:///{resolved.as_posix()}"


def get_settings() -> Settings:
    environment = os.getenv("ENVIRONMENT", "development").strip().lower()
    configured_secret = (
        os.getenv("JWT_SECRET_KEY")
        or os.getenv("TWIGGY_TOKEN_SECRET")
        or os.getenv("SECRET_KEY")
        or ""
    )
    jwt_secret_key = _validate_jwt_secret(configured_secret, environment)
    jwt_algorithm = os.getenv("JWT_ALGORITHM", "HS256").strip().upper()
    if jwt_algorithm != "HS256":
        raise RuntimeError("Unsupported JWT_ALGORITHM: only HS256 is supported")

    return Settings(
        database_url=_database_url(
            os.getenv("DATABASE_URL", DEFAULT_LOCAL_DATABASE_URL),
            environment=environment,
        ),
        environment=environment,
        port=int(os.getenv("PORT", "8000")),
        jwt_secret_key=jwt_secret_key,
        jwt_algorithm=jwt_algorithm,
        jwt_expiry_seconds=int(os.getenv("JWT_EXPIRY_SECONDS", "86400")),
        database_echo=_as_bool(os.getenv("DATABASE_ECHO")),
        database_pool_size=int(os.getenv("DATABASE_POOL_SIZE", "5")),
        database_max_overflow=int(os.getenv("DATABASE_MAX_OVERFLOW", "10")),
        database_pool_timeout_seconds=float(os.getenv("DATABASE_POOL_TIMEOUT_SECONDS", "30")),
        database_pool_recycle_seconds=int(os.getenv("DATABASE_POOL_RECYCLE_SECONDS", "1800")),
        database_connect_timeout_seconds=float(os.getenv("DATABASE_CONNECT_TIMEOUT_SECONDS", "10")),
        database_ssl_mode=os.getenv("DB_SSL_MODE") or None,
        auto_init_db=_as_bool(os.getenv("AUTO_INIT_DB"), default=environment != "production"),
        eval_endpoints_enabled=_as_bool(
            os.getenv("EVAL_ENDPOINTS_ENABLED"),
            default=environment != "production",
        ),
        order_simulator_enabled=_as_bool(
            os.getenv("ORDER_SIMULATOR_ENABLED"),
            default=environment != "production",
        ),
        simulator_poll_seconds=float(os.getenv("SIMULATOR_POLL_SECONDS", "5")),
        simulator_transition_seconds=float(os.getenv("SIMULATOR_TRANSITION_SECONDS", "30")),
        order_accepted_after_seconds=float(os.getenv("ORDER_ACCEPTED_AFTER_SECONDS", "15")),
        order_preparing_seconds=float(os.getenv("ORDER_PREPARING_SECONDS", "60")),
        order_out_for_delivery_seconds=float(os.getenv("ORDER_OUT_FOR_DELIVERY_SECONDS", "120")),
        cors_origins=tuple(
            origin.strip().rstrip("/")
            for origin in os.getenv(
                "CORS_ALLOWED_ORIGINS",
                os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"),
            ).split(",")
            if origin.strip() and origin.strip() != "*"
        ),
    )
