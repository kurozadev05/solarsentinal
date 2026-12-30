"""Observed NASA data under /api/nasa. Read-only; nothing here is predicted or simulated."""

from fastapi import APIRouter

from app.api.nasa import events, images, monitoring, regions

router = APIRouter(prefix="/api/nasa", tags=["NASA"])
router.include_router(events.router)
router.include_router(images.router)
router.include_router(regions.router)
router.include_router(monitoring.router)
