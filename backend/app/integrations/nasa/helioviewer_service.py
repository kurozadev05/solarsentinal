"""Observed solar images from the Helioviewer Project (SDO and SOHO)."""

import os
import re
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.infrastructure.tables import SolarImage
from app.integrations.nasa import repository
from app.integrations.nasa.nasa_config import get_nasa_settings
from app.integrations.nasa.provider_http import ProviderError, fetch, fetch_json
from app.integrations.nasa.sync import record_request

PROVIDER = "helioviewer"
NAME = "Helioviewer"
SOURCE = {"title": "The Helioviewer Project", "url": "https://helioviewer.org/"}


def _aia(source_id: int, wavelength: int, shows: str) -> dict:
    return {
        "source_id": source_id,
        "observatory": "SDO",
        "instrument": "AIA",
        "wavelength": f"{wavelength} Å",
        "shows": shows,
        "full_disk": True,
    }


# Source IDs as listed by Helioviewer's getDataSources on 2026-12-21.
INSTRUMENTS = {
    "aia-171": _aia(10, 171, "Quiet corona and magnetic loops, about 0.6 million K"),
    "aia-193": _aia(11, 193, "Corona, coronal holes and hot flare plasma"),
    "aia-304": _aia(13, 304, "Chromosphere and prominences, about 50,000 K"),
    "aia-131": _aia(9, 131, "Flaring regions, up to about 10 million K"),
    "aia-94": _aia(8, 94, "Flaring regions, about 6 million K"),
    "aia-211": _aia(12, 211, "Active regions, about 2 million K"),
    "aia-335": _aia(14, 335, "Active regions, about 2.5 million K"),
    "aia-1600": _aia(15, 1600, "Upper photosphere"),
    "hmi-continuum": {
        "source_id": 18,
        "observatory": "SDO",
        "instrument": "HMI",
        "wavelength": "6173 Å, visible light",
        "shows": "Surface and sunspots",
        "full_disk": True,
    },
    "hmi-magnetogram": {
        "source_id": 19,
        "observatory": "SDO",
        "instrument": "HMI",
        "wavelength": "6173 Å, polarized light",
        "shows": "Magnetic field towards or away from us: white and black",
        "full_disk": True,
    },
    "lasco-c2": {
        "source_id": 4,
        "observatory": "SOHO",
        "instrument": "LASCO C2",
        "wavelength": "white light",
        "shows": "Inner corona around a disk that covers the Sun",
        "full_disk": False,
    },
    "lasco-c3": {
        "source_id": 5,
        "observatory": "SOHO",
        "instrument": "LASCO C3",
        "wavelength": "white light",
        "shows": "Outer corona around a disk that covers the Sun",
        "full_disk": False,
    },
}
# Helioviewer always returns the nearest image, even if that is days away.
CLOSE_ENOUGH = timedelta(hours=3)
FILE_WIDTHS = (512, 1024, 2048)
_file_lock = threading.Lock()


class ImageNotFound(LookupError):
    pass


def _parse(key: str, body: dict) -> SolarImage:
    try:
        observed = datetime.strptime(body["date"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC)
        identifier = str(int(body["id"]))
        geometry = {
            "width_px": int(body["width"]),
            "height_px": int(body["height"]),
            "center_x_px": float(body["refPixelX"]),
            "center_y_px": float(body["refPixelY"]),
            "solar_radius_px": float(body["rsun"]) if body.get("rsun") else None,
            "rotation_deg": float(body.get("rotation") or 0),
        }
    except (KeyError, TypeError, ValueError) as error:
        raise ProviderError(f"{NAME}: unexpected image description ({error!r})") from error
    return SolarImage(
        source=PROVIDER,
        source_image_id=identifier,
        instrument_key=key,
        observed_at=observed,
        geometry=geometry,
        payload=body,
        quality="complete" if geometry["solar_radius_px"] else "partial",
        retrieved_at=datetime.now(UTC),
    )


def _ask(key: str, wanted: datetime) -> SolarImage:
    body = fetch_json(
        NAME,
        f"{get_nasa_settings().helioviewer_base_url}/getClosestImage/",
        {
            "date": wanted.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sourceId": INSTRUMENTS[key]["source_id"],
        },
    )
    if not isinstance(body, dict):
        raise ProviderError(f"{NAME}: unexpected answer")
    if "error" in body:
        raise ProviderError(f"{NAME}: {str(body['error'])[:200]}")
    return _parse(key, body)


def get_closest(key: str, wanted: datetime) -> SolarImage:
    """The image nearest to a time. Raises ImageNotFound if none is within three hours."""
    now = datetime.now(UTC)
    wanted = min(wanted, now)
    # An archive image does not change. For recent times, a closer one may have arrived.
    tolerance = timedelta(minutes=2) if now - wanted > timedelta(days=2) else timedelta(0)
    with repository.open_session() as session:
        if tolerance and (stored := _nearest(session, key, wanted, tolerance)):
            return stored
    try:
        image = _ask(key, wanted)
    except ProviderError as error:
        record_request(PROVIDER, "images", wanted.date(), str(error))
        raise
    record_request(PROVIDER, "images", wanted.date(), None)
    with repository.open_session() as session:
        if abs(image.observed_at - wanted) > CLOSE_ENOUGH:
            raise ImageNotFound(
                f"The nearest image is from {image.observed_at:%Y-%m-%d %H:%M} UTC, "
                "more than three hours away."
            )
        known = session.scalar(
            select(SolarImage).where(
                SolarImage.source == PROVIDER, SolarImage.source_image_id == image.source_image_id
            )
        )
        if known:
            return known
        session.add(image)
        session.commit()
        return image


def _nearest(session, key: str, wanted: datetime, tolerance: timedelta) -> SolarImage | None:
    rows = session.scalars(
        select(SolarImage).where(
            SolarImage.instrument_key == key,
            SolarImage.observed_at >= wanted - tolerance,
            SolarImage.observed_at <= wanted + tolerance,
        )
    )
    return min(rows, key=lambda row: abs(row.observed_at - wanted), default=None)


def list_images(key: str | None, start: date, end: date) -> list[SolarImage]:
    first, last = repository.day_bounds(start, end)
    query = select(SolarImage).where(SolarImage.observed_at >= first, SolarImage.observed_at < last)
    if key:
        query = query.where(SolarImage.instrument_key == key)
    with repository.open_session() as session:
        return list(session.scalars(query.order_by(SolarImage.observed_at.desc())))


def get_file(image_id: str, width: int) -> Path:
    """Path of the cached JPEG, downloaded on first use."""
    if not re.fullmatch(r"\d{1,20}", image_id) or width not in FILE_WIDTHS:
        raise ImageNotFound("No such image.")
    with repository.open_session() as session:
        known = session.scalar(
            select(SolarImage.id).where(
                SolarImage.source == PROVIDER, SolarImage.source_image_id == image_id
            )
        )
    if known is None:  # serve only images that were looked up, not arbitrary IDs
        raise ImageNotFound("No such image.")
    settings = get_nasa_settings()
    path = settings.image_cache_dir / f"{image_id}-{width}.jpg"
    with _file_lock:
        if path.exists():
            return path
        response = fetch(
            NAME,
            f"{settings.helioviewer_base_url}/downloadImage/",
            {"id": image_id, "width": width, "type": "jpg"},
        )
        if not response.content.startswith(b"\xff\xd8\xff"):
            raise ProviderError(f"{NAME}: the answer is not a JPEG image")
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(response.content)
        os.replace(partial, path)
    return path
