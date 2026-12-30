import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, live, nasa, v1
from app.api.errors import register_error_handlers
from app.core.config import get_settings
from app.services.data_scheduler import run_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    scheduler = asyncio.create_task(run_scheduler())
    yield
    scheduler.cancel()


app = FastAPI(title="Solar Sentinel API", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET"],
)
register_error_handlers(app)
app.include_router(health.router)
app.include_router(v1.router)
app.include_router(nasa.router)
app.include_router(live.router)
