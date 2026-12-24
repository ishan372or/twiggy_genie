from __future__ import annotations

import asyncio
import logging
import threading
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator

from fastapi import FastAPI

from .api.auth import router as auth_router
from .api.carts import router as cart_router
from .api.eval import router as eval_router
from .api.menus import router as menu_router
from .api.orders import router as order_router
from .api.restaurants import router as restaurant_router
from .api.users import router as user_router
from .database import engine

try:
    from ..order_simulator import run_forever
except ImportError:  
    from order_simulator import run_forever

logger = logging.getLogger("twiggy.api")

async def _run_simulator(stop_event: threading.Event) -> None:
    try:
        await asyncio.to_thread(run_forever, stop_event)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.exception("Order simulator exited before shutdown")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting Twiggy Genie API")
    stop_event = threading.Event()
    simulator_task = asyncio.create_task(_run_simulator(stop_event))
    app.state.simulator_stop_event = stop_event
    app.state.simulator_task = simulator_task
    try:
        yield
    finally:
        logger.info("Shutting down Twiggy Genie API")
        stop_event.set()
        try:
            await asyncio.wait_for(asyncio.shield(simulator_task), timeout=10)
        except asyncio.TimeoutError:
            logger.warning("Order simulator did not stop within the shutdown timeout")
            simulator_task.cancel()
            with suppress(asyncio.CancelledError):
                await simulator_task
        except asyncio.CancelledError:
            logger.info("Order simulator task was cancelled")
        except Exception:
            logger.exception("Order simulator stopped with an error")
        finally:
            await asyncio.to_thread(engine.dispose)

app = FastAPI(
    title="Twiggy Genie API",
    description="AI-powered food ordering platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(user_router)
app.include_router(restaurant_router)
app.include_router(menu_router)
app.include_router(cart_router)
app.include_router(order_router)
app.include_router(eval_router)

@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "Welcome to Twiggy Genie API", "status": "running"}

@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "healthy", "service": "twiggy-genie-api"}
