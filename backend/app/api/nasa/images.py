"""Observed solar images from Helioviewer."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.api.nasa.schemas import Image, ImageList
from app.infrastructure.tables import SolarImage
from app.integrations.nasa import helioviewer_service as helioviewer
from app.integrations.nasa.provider_http import ProviderError

router = APIRouter(prefix="/solar-images")
InstrumentKey = Literal[tuple(helioviewer.INSTRUMENTS)]


def _present(row: SolarImage, request: Request, wanted: datetime | None = None) -> Image:
    about = helioviewer.INSTRUMENTS[row.instrument_key]
    file = request.url_for("image_file", image_id=row.source_image_id)
    return Image(
        image_id=row.source_image_id,
        instrument_key=row.instrument_key,
        observed_at=row.observed_at,
        requested_time=wanted,
        geometry=row.geometry,
        quality=row.quality,
        file_url=str(file),
        source=helioviewer.SOURCE,
        **{k: v for k, v in about.items() if k != "source_id"},
    )


@router.get("")
def stored_images(
    request: Request,
    start_date: date,
    end_date: date,
    instrument: InstrumentKey | None = None,
) -> ImageList:
    """Images that were looked up before and are stored."""
    rows = helioviewer.list_images(instrument, start_date, end_date)
    return ImageList(items=[_present(row, request) for row in rows])


@router.get("/instruments")
def instruments() -> dict:
    items = [
        {"key": key} | {k: v for k, v in about.items() if k != "source_id"}
        for key, about in helioviewer.INSTRUMENTS.items()
    ]
    return {"items": items, "next_cursor": None}


@router.get("/closest")
def closest_image(
    request: Request,
    instrument: InstrumentKey = "aia-193",
    time: Annotated[datetime | None, Query(description="ISO 8601 with zone. Default: now")] = None,
) -> Image:
    if time and time.tzinfo is None:
        raise HTTPException(422, "time needs a zone, for example 2021-10-28T15:35:00Z")
    wanted = (time or datetime.now(UTC)).astimezone(UTC)
    try:
        return _present(helioviewer.get_closest(instrument, wanted), request, wanted)
    except helioviewer.ImageNotFound as error:
        raise HTTPException(404, str(error)) from error
    except ProviderError as error:
        raise HTTPException(502, str(error)) from error


@router.get("/{image_id}/file", name="image_file", response_class=FileResponse)
def image_file(image_id: str, width: Annotated[int, Query()] = 1024) -> FileResponse:
    try:
        path = helioviewer.get_file(image_id, width)
    except helioviewer.ImageNotFound as error:
        raise HTTPException(404, str(error)) from error
    except ProviderError as error:
        raise HTTPException(502, str(error)) from error
    headers = {"Cache-Control": "public, max-age=31536000, immutable"}
    return FileResponse(path, media_type="image/jpeg", headers=headers)
