"""SHARP magnetic parameters from Stanford's JSOC.

STATUS: written from JSOC's documented query interface, but no request has succeeded yet from
the machine it was developed on. app.integrations.nasa.check tests it. Until then the API
reports it as pending.
"""

import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.infrastructure.tables import RegionObservation
from app.integrations.nasa import repository
from app.integrations.nasa.nasa_config import get_nasa_settings
from app.integrations.nasa.provider_http import ProviderError, fetch_json
from app.integrations.nasa.sync import SyncState, ensure_fresh

PROVIDER = "jsoc"
NAME = "JSOC"
SOURCE = {"title": "SDO/HMI SHARP, Stanford JSOC", "url": "http://jsoc.stanford.edu/"}

# SHARP keyword: name of the same quantity in the model's feature schema.
FEATURE_OF_KEYWORD = {
    "TOTUSJH": "sharp_totusjh",
    "TOTPOT": "sharp_totpot",
    "TOTUSJZ": "sharp_totusjz",
    "ABSNJZH": "sharp_absnjzh",
    "SAVNCPP": "sharp_savncpp",
    "USFLUX": "sharp_usflux",
    "AREA_ACR": "sharp_area_acr",
    "MEANPOT": "sharp_meanpot",
    "R_VALUE": "sharp_r_value",
    "SHRGT45": "sharp_shrgt45",
}
KEYWORDS = ["HARPNUM", "NOAA_ARS", "T_REC", "LAT_FWT", "LON_FWT", "QUALITY", *FEATURE_OF_KEYWORD]
# TAI minus UTC, by the date from which it applies.
LEAP_SECONDS = [
    (datetime(2017, 1, 1, tzinfo=UTC), 37),
    (datetime(2015, 7, 1, tzinfo=UTC), 36),
    (datetime(2012, 7, 1, tzinfo=UTC), 35),
    (datetime(2009, 1, 1, tzinfo=UTC), 34),
]


def tai_to_utc(text: str) -> datetime:
    """Convert T_REC, such as 2021.10.28_00:00:00_TAI."""
    time = datetime.strptime(text, "%Y.%m.%d_%H:%M:%S_TAI").replace(tzinfo=UTC)
    offset = next(seconds for since, seconds in LEAP_SECONDS if time >= since)
    return time - timedelta(seconds=offset)


def _number(text) -> float | None:
    try:
        value = float(text)
    except (TypeError, ValueError):  # JSOC writes MISSING for absent values
        return None
    return value if math.isfinite(value) else None


def parse_records(body: dict, series: str) -> list[RegionObservation]:
    if not isinstance(body, dict) or body.get("status") != 0:
        error = body.get("error") if isinstance(body, dict) else None
        raise ProviderError(f"{NAME}: the query failed ({error or 'no reason given'})")
    columns = {k["name"]: k["values"] for k in body.get("keywords") or []}
    if missing := [name for name in KEYWORDS if name not in columns]:
        raise ProviderError(f"{NAME}: expected keywords are missing: {', '.join(missing)}")
    rows = []
    for i in range(int(body.get("count") or 0)):
        record = {name: columns[name][i] for name in KEYWORDS}
        measurements = {f: _number(record[k]) for k, f in FEATURE_OF_KEYWORD.items()}
        latitude, longitude = _number(record["LAT_FWT"]), _number(record["LON_FWT"])
        issues = [f"{name} missing" for name, value in measurements.items() if value is None]
        # Any set bit in QUALITY means that something was unusual about the source images.
        if int(str(record["QUALITY"]), 0) != 0:
            issues.append(f"source image flagged: QUALITY {record['QUALITY']}")
        known = latitude is not None and longitude is not None
        rows.append(
            RegionObservation(
                series=series,
                patch_number=int(record["HARPNUM"]),
                active_regions=[
                    int(n) for n in str(record["NOAA_ARS"]).split(",") if n.isdigit() and int(n)
                ],
                observed_at=tai_to_utc(record["T_REC"]),
                source_time=record["T_REC"],
                measurements=measurements,
                position={"latitude_deg": latitude, "longitude_deg": longitude} if known else None,
                payload=record,
                quality="partial" if issues else "complete",
                issues=issues,
                retrieved_at=datetime.now(UTC),
            )
        )
    return rows


def _import(now: datetime) -> tuple[int, int]:
    settings = get_nasa_settings()
    series = settings.jsoc_sharp_series
    # Near-real-time records arrive with a delay, so ask for a window and keep the newest time.
    start = (now - timedelta(hours=12)).strftime("%Y.%m.%d_%H:%M:%S_TAI")
    body = fetch_json(
        NAME,
        f"{settings.jsoc_base_url}/jsoc_info",
        {"op": "rs_list", "ds": f"{series}[][{start}/12h]", "key": ",".join(KEYWORDS)},
    )
    rows = parse_records(body, series)
    if not rows:
        return 0, 0
    newest = max(row.observed_at for row in rows)
    rows = [row for row in rows if row.observed_at == newest]
    with repository.open_session() as session, session.begin():
        known = set(
            session.scalars(
                select(RegionObservation.patch_number).where(
                    RegionObservation.series == series, RegionObservation.observed_at == newest
                )
            )
        )
        session.add_all(row for row in rows if row.patch_number not in known)
    return len(rows), 0


def get_latest() -> tuple[list[RegionObservation], SyncState]:
    now = datetime.now(UTC)
    state = ensure_fresh(PROVIDER, "sharp", now.date(), now.date(), lambda: _import(now))
    with repository.open_session() as session:
        newest = session.scalar(
            select(RegionObservation.observed_at)
            .order_by(RegionObservation.observed_at.desc())
            .limit(1)
        )
        if newest is None:
            return [], state
        rows = session.scalars(
            select(RegionObservation)
            .where(RegionObservation.observed_at == newest)
            .order_by(RegionObservation.patch_number)
        )
        return list(rows), state


def compare_with_model(features: list[str]) -> dict:
    """Which of the model's inputs SHARP can supply. Computed, never assumed."""
    available = set(FEATURE_OF_KEYWORD.values())
    missing = [name for name in features if name not in available]
    return {
        "compatible": not missing,
        "available": [name for name in features if name in available],
        "missing": missing,
        "explanation": "All inputs are available."
        if not missing
        else f"The model needs {len(features)} inputs. SHARP supplies "
        f"{len(features) - len(missing)}. The other {len(missing)} describe the core of a "
        "region (HED). A research team computed them from the magnetic field maps, and no "
        "public live service provides them. The model is therefore not called with live data.",
    }
