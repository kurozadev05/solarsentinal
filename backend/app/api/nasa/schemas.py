from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.api.v1.schemas import Source


class Sync(BaseModel):
    """fresh: up to date. stale: older stored data, because the provider did not answer."""

    model_config = ConfigDict(from_attributes=True)

    status: str
    last_success_at: datetime | None
    error: str | None


class Event(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category: str
    source_event_id: str
    event_time: datetime
    source_url: str | None
    details: dict
    quality: str
    issues: list[str]
    retrieved_at: datetime


class EventPage(BaseModel):
    start_date: date
    end_date: date
    total: int
    items: list[Event]
    next_cursor: str | None
    source: Source
    sync: Sync


class Image(BaseModel):
    image_id: str
    instrument_key: str
    observatory: str
    instrument: str
    wavelength: str
    shows: str
    full_disk: bool
    observed_at: datetime
    requested_time: datetime | None = None
    geometry: dict
    quality: str
    file_url: str
    source: Source
    note: str = "A flat image. It is not a measurement of the three-dimensional magnetic field."


class ImageList(BaseModel):
    items: list[Image]
    next_cursor: str | None = None


class RegionMeasurement(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    series: str
    patch_number: int
    active_regions: list[int]
    observed_at: datetime
    source_time: str
    measurements: dict[str, float | None]
    position: dict | None
    quality: str
    issues: list[str]


class RegionMeasurementList(BaseModel):
    integration: str
    items: list[RegionMeasurement]
    next_cursor: str | None = None
    source: Source
    sync: Sync | None
    problem: str | None
    model_compatibility: dict | None
