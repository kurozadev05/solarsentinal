"""Version 1 of the public API. One router module per resource."""

from fastapi import APIRouter

from app.api.v1 import active_regions, flares, model

router = APIRouter(prefix="/api/v1")
router.include_router(active_regions.router)
router.include_router(flares.router)
router.include_router(model.router)
