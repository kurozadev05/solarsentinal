from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, v1
from app.api.errors import register_error_handlers
from app.core.config import get_settings

app = FastAPI(title="Solar Sentinel API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET"],
)
register_error_handlers(app)
app.include_router(health.router)
app.include_router(v1.router)
