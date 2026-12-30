"""Current SHARP measurements, and whether the AI model could use them."""

from fastapi import APIRouter

from app.api.nasa.schemas import RegionMeasurementList
from app.infrastructure.ai_client import AIServiceError, call_ai
from app.integrations.nasa import jsoc_service
from app.integrations.nasa.provider_http import ProviderError

router = APIRouter()


@router.get("/active-regions")
def active_regions() -> RegionMeasurementList:
    """Pending integration: without an answer from JSOC, items is empty and problem says why."""
    items, state, problem = [], None, None
    try:
        items, state = jsoc_service.get_latest()
    except ProviderError as error:
        problem = str(error)
    try:
        compatibility = jsoc_service.compare_with_model(call_ai("GET", "/model-info")["features"])
    except AIServiceError:
        compatibility = None  # the schema of the loaded model is unknown right now
    return RegionMeasurementList(
        integration="available" if state else "pending",
        items=items,
        source=jsoc_service.SOURCE,
        sync=state,
        problem=problem,
        model_compatibility=compatibility,
    )
