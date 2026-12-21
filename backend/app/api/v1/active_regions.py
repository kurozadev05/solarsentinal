from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException

from app.api.v1.schemas import ActiveRegionList, RegionPrediction
from app.domain.observations import assess
from app.infrastructure.ai_client import AIServiceError
from app.infrastructure.snapshot import load_snapshot
from app.services.predictions import InputsUnavailable, RegionNotFound, predict_region

router = APIRouter(prefix="/active-regions", tags=["active regions"])


@router.get("")
def list_active_regions() -> ActiveRegionList:
    """Regions of the historical snapshot, with observed positions."""
    snapshot, now = load_snapshot(), datetime.now(UTC)
    items = [r | {"data_quality": assess(r["observation"], now)} for r in snapshot["regions"]]
    return ActiveRegionList(snapshot_time=snapshot["snapshot_time"], items=items)


@router.get("/{number}/prediction")
def get_prediction(number: int) -> RegionPrediction:
    """The AI service's answer for the region's last observation before the snapshot."""
    try:
        return RegionPrediction.model_validate(predict_region(number))
    except RegionNotFound as error:
        raise HTTPException(404, str(error)) from error
    except InputsUnavailable as error:
        raise HTTPException(409, str(error)) from error
    except AIServiceError as error:
        raise HTTPException(error.status, str(error)) from error
