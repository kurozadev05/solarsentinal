"""Raw access to DONKI. Returns records exactly as NASA sends them."""

from collections.abc import Iterator
from datetime import date, timedelta

from app.integrations.nasa.nasa_config import get_nasa_settings
from app.integrations.nasa.provider_http import ProviderError, fetch_json

# Our name for each category, and DONKI's.
CATEGORIES = {
    "flare": "FLR",
    "cme": "CME",
    "cme_analysis": "CMEAnalysis",
    "geomagnetic_storm": "GST",
    "solar_particle_event": "SEP",
    "interplanetary_shock": "IPS",
    "notification": "notifications",
}
# Other users report that the new server refuses more than 60 days per request.
MAX_DAYS_PER_REQUEST = 30


def split_range(start: date, end: date) -> Iterator[tuple[date, date]]:
    while start <= end:
        last = min(end, start + timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        yield start, last
        start = last + timedelta(days=1)


def get_records(category: str, start: date, end: date) -> list[dict]:
    """All records from start to end. Both days are included, in UTC."""
    settings = get_nasa_settings()
    records: list[dict] = []
    for first, last in split_range(start, end):
        params = {"startDate": first.isoformat(), "endDate": last.isoformat()}
        if category == "notification":
            params["type"] = "all"
        elif category == "cme_analysis":
            params["mostAccurateOnly"] = "false"
        body = fetch_json("NASA DONKI", f"{settings.donki_base_url}/{CATEGORIES[category]}", params)
        if body is None:
            continue
        if not isinstance(body, list):
            raise ProviderError("NASA DONKI: expected a list of records")
        records += body
    return records
