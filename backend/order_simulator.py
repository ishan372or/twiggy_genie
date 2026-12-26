from __future__ import annotations

import argparse
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from sqlalchemy import update

try:
    from app.config import get_settings
    from app.database import SessionLocal, init_db
    from app.models.order import Order
except ModuleNotFoundError:  # pragma: no cover - supports `python -m backend.order_simulator`
    from backend.app.config import get_settings
    from backend.app.database import SessionLocal, init_db
    from backend.app.models.order import Order

logger = logging.getLogger("twiggy.simulator")

TRANSITIONS = {
    "pending": "placed",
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
        "placed": settings.order_accepted_after_seconds,
        # Accepted is an explicit persisted state; it advances on the next
        # polling cycle, while the preparing and delivery stages own the
        # meaningful elapsed durations.
        "accepted": 0.0,
        "confirmed": settings.simulator_transition_seconds,
        "preparing": settings.order_preparing_seconds,
        "out_for_delivery": settings.order_out_for_delivery_seconds,
    }


def _utc(value: datetime | None) -> datetime:
    current = value or datetime.now(timezone.utc)
    return current.replace(tzinfo=timezone.utc) if current.tzinfo is None else current


def advance_order(order: Order, *, now: datetime | None = None, delays: dict[str, float] | None = None) -> bool:
    status = (order.status or "").lower()
    if status in {"cancelled", "delivered"} or status not in TRANSITIONS:
        return False
    current_time = _utc(now)
    if status == "out_for_delivery" and order.estimated_delivery_at:
        if current_time < _utc(order.estimated_delivery_at):
            return False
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
            old_status = order.status
            if advance_order(order, now=now, delays=delays):
                new_status = order.status
                order.status = old_status
                result = db.execute(
                    update(Order)
                    .where(Order.id == order.id, Order.status == old_status)
                    .values(status=new_status, updated_at=_utc(now))
                )
                if not result.rowcount:
                    continue
                changed += 1
                logger.info("Order %s transitioned from %s to %s", order.id, old_status, new_status)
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
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    init_db()
    if args.once:
        run_once()
        return
    stop_event = threading.Event()
    interval = args.interval if args.interval is not None else get_settings().simulator_poll_seconds
    try:
        while True:
            run_once()
            time.sleep(interval)
    except KeyboardInterrupt:
        stop_event.set()
        logger.info("Order simulator stopped")


if __name__ == "__main__":
    main()
