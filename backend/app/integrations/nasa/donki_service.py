"""Space-weather events for a range of days, from the database, refreshed from DONKI."""

import logging
from datetime import date

from app.integrations.nasa import donki_client, repository
from app.integrations.nasa.donki_parser import InvalidRecord, parse_record
from app.integrations.nasa.sync import SyncState, ensure_fresh

log = logging.getLogger("uvicorn.error")

PROVIDER = "donki"
SOURCE = {
    "title": "NASA/CCMC DONKI (Database Of Notifications, Knowledge, Information)",
    "url": "https://ccmc.gsfc.nasa.gov/tools/DONKI/",
}
CLASS_VALUE = {"A": 1e-8, "B": 1e-7, "C": 1e-6, "M": 1e-5, "X": 1e-4}


def _import(category: str, start: date, end: date) -> tuple[int, int]:
    events, rejected = [], 0
    for record in donki_client.get_records(category, start, end):
        try:
            events.append(parse_record(category, record))
        except InvalidRecord as error:
            rejected += 1
            log.warning("DONKI %s record rejected: %s", category, error)
    with repository.open_session() as session, session.begin():
        repository.save_events(session, PROVIDER, events)
    return len(events), rejected


def get_events(category: str, start: date, end: date) -> tuple[list, SyncState]:
    state = ensure_fresh(PROVIDER, category, start, end, lambda: _import(category, start, end))
    with repository.open_session() as session:
        return repository.list_events(session, category, start, end), state


def flare_strength(flare_class: str | None) -> float:
    """Peak X-ray irradiance in W/m2, to compare classes such as C9 and M1."""
    try:
        return CLASS_VALUE[flare_class[0]] * float(flare_class[1:] or 1)
    except (KeyError, IndexError, TypeError, ValueError):
        return 0.0
