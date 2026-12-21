from datetime import datetime

from pydantic import BaseModel, ConfigDict


class Source(BaseModel):
    title: str
    url: str


class Position(BaseModel):
    latitude_deg: float
    longitude_deg: float
    valid_at: datetime
    source: Source


class Observation(BaseModel):
    observed_at: datetime
    measurements: dict[str, float | None]
    source: Source


class DataQuality(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: str
    missing_inputs: list[str]
    age_days: float | None
    stale: bool


class ActiveRegion(BaseModel):
    active_region: int
    position: Position
    observation: Observation | None
    data_quality: DataQuality


class ActiveRegionList(BaseModel):
    snapshot_time: datetime
    items: list[ActiveRegion]
    next_cursor: str | None = None


class ObservedCme(BaseModel):
    first_seen: datetime
    instrument: str
    width_deg: float
    plane_of_sky_speed_km_s: float
    source: Source


class Flare(BaseModel):
    id: str
    active_region: int
    flare_class: str
    start: datetime
    peak: datetime
    end: datetime
    source: Source
    cme: ObservedCme | None


class FlareList(BaseModel):
    items: list[Flare]
    next_cursor: str | None = None


class RegionPrediction(BaseModel):
    active_region: int
    observed_at: datetime
    data_quality: DataQuality
    in_unseen_test_period: bool
    prediction: dict  # passed on exactly as the AI service returned it
    explanation: dict | None
