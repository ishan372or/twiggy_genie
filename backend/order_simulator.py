from __future__ import annotations

import argparse
import logging
import signal
import threading
from datetime import datetime, timedelta, timezone

try:
    from app.config import get_settings
    from app.database import SessionLocal, engine, init_db
    from app.models.order import Order
except ModuleNotFoundError:  
    from backend.app.config import get_settings
    from backend.app.database import SessionLocal, engine, init_db
    from backend.app.models.order import Order

logger = logging.getLogger("twiggy.simulator")

TRANSITIONS = {
    "pending": "confirmed",
    "placed": "accepted",
    "accepted": "preparing",
    "confirmed": "preparing",
    "preparing": "out_for_delivery",
    "out_for_delivery": "delivered",
}

def transition_delays() -> dict[str, float]:
    settings = get_settings()
    return {
        "pending": settings.simulator_transition_seconds,
        "placed": settings.simulator_transition_seconds,
        "accepted": settings.simulator_transition_seconds,
        "confirmed": settings.simulator_transition_seconds,
        "preparing": settings.simulator_transition_seconds,
        "out_for_delivery": settings.simulator_transition_seconds,
    }

def _utc(value: datetime | None) -> datetime:
    current = value or datetime.now(timezone.utc)
    return current.replace(tzinfo=timezone.utc) if current.tzinfo is None else current

def advance_order(order: Order, *, now: datetime | None = None, delays: dict[str, float] | None = None) -> bool:
    status = (order.status or "").lower()
    if status in {"cancelled", "delivered"} or status not in TRANSITIONS:
        return False
    current_time = _utc(now)
    last_change = _utc(order.updated_at or order.created_at)
    delay = (delays or transition_delays()).get(status, 0)
    if current_time < last_change + timedelta(seconds=delay):
        return False
    order.status = TRANSITIONS[status]
    return True

def run_once(db=None, *, now: datetime | None = None, delays: dict[str, float] | None = None) -> int:
    owns_session = db is None
    db = db or SessionLocal()
    changed = 0
    try:
        orders = list(db.query(Order).filter(Order.status.notin_(["cancelled", "delivered"])).all())
        for order in orders:
            if advance_order(order, now=now, delays=delays):
                changed += 1
                logger.info("Order %s transitioned to %s", order.id, order.status)
        if changed:
            db.commit()
        return changed
    except Exception:
        db.rollback()
        logger.exception("Order simulator iteration failed")
        raise
    finally:
        if owns_session:
            db.close()

def run_forever(stop_event: threading.Event | None = None) -> None:
    settings = get_settings()
    stop_event = stop_event or threading.Event()
    while not stop_event.is_set():
        run_once()
        stop_event.wait(settings.simulator_poll_seconds)

def main() -> None:
    parser = argparse.ArgumentParser(description="Advance Twiggy Genie orders through their lifecycle")
    parser.add_argument("--once", action="store_true", help="Process one simulator iteration")
    parser.add_argument("--interval", type=float, help="Override the polling interval in seconds")
    parser.add_argument(
        "--initialize-schema",
        action="store_true",
        help="Use development-only SQLAlchemy schema creation before starting; prefer Alembic in production",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    if engine.dialect.name == "sqlite":
        logger.info("Order simulator SQLite database path: %s", engine.url.database)
    if args.initialize_schema or settings.auto_init_db:
        init_db()
    if args.once:
        run_once()
        return
    stop_event = threading.Event()

    def _handle_stop(signum, _frame) -> None:
        logger.info("Received signal %s; stopping order simulator", signum)
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_stop)
        except (ValueError, OSError):
            pass
    interval = args.interval if args.interval is not None else settings.simulator_poll_seconds
    logger.info("Order simulator started (poll_interval=%.1fs)", interval)
    while not stop_event.is_set():
        try:
            run_once()
        except Exception:
            logger.exception("Order simulator iteration failed; continuing after backoff")
        stop_event.wait(interval)
    logger.info("Order simulator stopped")


if __name__ == "__main__":
    main()
