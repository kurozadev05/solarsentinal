from fastapi import APIRouter

from app.api.v1.schemas import FlareList
from app.infrastructure.snapshot import load_snapshot

router = APIRouter(prefix="/flares", tags=["flares"])


@router.get("")
def list_flares() -> FlareList:
    """Observed flares around the snapshot, in time order."""
    return FlareList(items=sorted(load_snapshot()["flares"], key=lambda f: f["peak"]))
