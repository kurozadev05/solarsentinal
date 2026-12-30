"""Current conditions under /api/live, from NOAA. Monitoring only: nothing here is our forecast.

Flares, CMEs and solar images already exist under /api/nasa and are not repeated here.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.api.v1.schemas import Source
from app.infrastructure.ai_client import AIServiceError, call_ai
from app.integrations.nasa import jsoc_service
from app.integrations.nasa.nasa_config import get_nasa_settings
from app.integrations.noaa.datasets import DATASETS
from app.services.live_data_manager import get_live_data

router = APIRouter(prefix="/api/live", tags=["live"])


class LiveData(BaseModel):
    dataset: str
    title: str
    status: Literal["fresh", "stale"]
    observed_at: datetime | None
    retrieved_at: datetime
    checked_at: datetime | None
    next_update_at: datetime | None
    last_error: str | None
    units: dict[str, str]
    source: Source
    items: list[dict]
    next_cursor: None = None


def _answer(name: str) -> LiveData:
    manager = get_live_data()
    state = manager.read(name)
    status = manager.freshness(name)
    if status == "unavailable":
        reason = state.last_error or "no data was received yet"
        raise HTTPException(503, f"{DATASETS[name].title} is unavailable. {reason}")
    return LiveData(
        dataset=name,
        title=DATASETS[name].title,
        status=status,
        observed_at=manager.observed_at(name),
        retrieved_at=state.retrieved_at,
        checked_at=state.checked_at,
        next_update_at=state.next_update_at,
        last_error=state.last_error,
        units=DATASETS[name].units,
        source=Source(title="NOAA Space Weather Prediction Center", url=manager.url(name)),
        items=state.rows,
    )


@router.get("/xray")
def xray() -> LiveData:
    """24 hours of 1-minute X-ray flux. flare_class is derived from the long band."""
    return _answer("xray")


@router.get("/solar-wind")
def solar_wind() -> LiveData:
    """24 hours of 1-minute speed, density and temperature at the L1 point."""
    return _answer("solar-wind")


@router.get("/solar-wind/magnetic-field")
def magnetic_field() -> LiveData:
    """24 hours of 1-minute Bt and Bz (GSM) at the L1 point."""
    return _answer("magnetic-field")


@router.get("/kp-index")
def kp_index() -> LiveData:
    """Three-hour Kp. kind is observed, estimated or predicted (NOAA's forecast)."""
    return _answer("kp-index")


@router.get("/alerts")
def alerts() -> LiveData:
    return _answer("alerts")


@router.get("/solar-regions")
def solar_regions() -> LiveData:
    """Regions of the newest day, with positions and NOAA forecasters' flare chances."""
    return _answer("solar-regions")


@router.get("/radio-flux")
def radio_flux() -> LiveData:
    return _answer("radio-flux")


@router.get("/flare-probabilities")
def flare_probabilities() -> LiveData:
    """Forecast by NOAA forecasters for the whole disk. Not a result of our AI model."""
    return _answer("flare-probabilities")


@router.get("/ai-prediction")
def ai_prediction() -> dict:
    """Whether our model can score the Sun right now. It cannot, and this says why."""
    reasons = []
    try:
        info = call_ai("GET", "/model-info")
    except AIServiceError as error:
        return {"available": False, "reasons": [str(error)], "missing_inputs": None}
    comparison = jsoc_service.compare_with_model(info["features"])
    missing = comparison["missing"]
    if missing:
        reasons.append(comparison["explanation"])
    if not info["is_24_hour_forecast"]:
        reasons.append(
            "The model does not forecast flares. It judges how strong a flare would be, "
            "for regions that are known to be about to flare."
        )
    reasons.append(
        "Current SHARP values have not been checked against the archive values used in training."
    )
    return {"available": False, "reasons": reasons, "missing_inputs": missing}


@router.get("/status")
def status() -> dict:
    """Update times, health and freshness of every live dataset. Contacts no provider."""
    manager = get_live_data()
    items = []
    for name, state in manager.states.items():
        items.append(
            {
                "dataset": name,
                "title": DATASETS[name].title,
                "status": manager.freshness(name),
                "observed_at": manager.observed_at(name),
                "last_success_at": state.checked_at or state.retrieved_at,
                "next_update_at": state.next_update_at,
                "polling": not manager.is_idle(state),
                "interval_seconds": manager.interval(name).total_seconds(),
                "last_error": state.last_error,
                "url": manager.url(name),
            }
        )
    return {
        "items": items,
        "on_request": {
            "donki_refresh_minutes": get_nasa_settings().nasa_recent_refresh_minutes,
            "details": "/api/nasa/sync-status",
        },
        "next_cursor": None,
    }
