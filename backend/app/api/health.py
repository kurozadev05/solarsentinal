from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.infrastructure.ai_client import check_ai
from app.infrastructure.database import check_database

router = APIRouter(prefix="/health", tags=["health"])


class Readiness(BaseModel):
    status: Literal["ok", "degraded", "unavailable"]
    checks: dict[str, str]


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", responses={503: {"model": Readiness}})
def ready(response: Response) -> Readiness:
    """The database is required. Without the AI service, history still works: degraded."""
    checks = {"database": check_database(), "ai": check_ai()}
    if checks["database"] != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Readiness(status="unavailable", checks=checks)
    return Readiness(status="ok" if checks["ai"] == "ok" else "degraded", checks=checks)
