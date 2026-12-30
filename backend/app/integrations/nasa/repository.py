"""Database access for NASA data."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.infrastructure.database import get_engine
from app.infrastructure.tables import RegionObservation, SolarImage, SpaceWeatherEvent, SyncRun
from app.integrations.nasa.donki_parser import Event


def open_session() -> Session:
    return Session(get_engine(), expire_on_commit=False)


def save_events(session: Session, source: str, events: list[Event]) -> None:
    """Insert new events and update known ones, matched by the provider's ID."""
    now = datetime.now(UTC)
    unique = {(e.category, e.source_event_id): e for e in events}
    for category in {c for c, _ in unique}:
        ids = [i for c, i in unique if c == category]
        known: dict[str, SpaceWeatherEvent] = {}
        for first in range(0, len(ids), 500):  # databases limit the length of IN lists
            query = select(SpaceWeatherEvent).where(
                SpaceWeatherEvent.source == source,
                SpaceWeatherEvent.category == category,
                SpaceWeatherEvent.source_event_id.in_(ids[first : first + 500]),
            )
            known |= {row.source_event_id: row for row in session.scalars(query)}
        for identifier in ids:
            event = unique[category, identifier]
            row = known.get(identifier)
            if row is None:
                row = SpaceWeatherEvent(
                    source=source,
                    category=category,
                    source_event_id=identifier,
                    first_retrieved_at=now,
                )
                session.add(row)
            row.event_time = event.event_time
            row.source_url = event.source_url
            row.details = event.details
            row.payload = event.payload
            row.quality = event.quality
            row.issues = event.issues
            row.retrieved_at = now


def day_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    first = datetime(start.year, start.month, start.day, tzinfo=UTC)
    return first, datetime(end.year, end.month, end.day, tzinfo=UTC) + timedelta(days=1)


def list_events(session: Session, category: str, start: date, end: date):
    """Events of both days and everything between, newest first."""
    first, last = day_bounds(start, end)
    query = (
        select(SpaceWeatherEvent)
        .where(
            SpaceWeatherEvent.category == category,
            SpaceWeatherEvent.event_time >= first,
            SpaceWeatherEvent.event_time < last,
        )
        .order_by(SpaceWeatherEvent.event_time.desc(), SpaceWeatherEvent.id)
    )
    return list(session.scalars(query))


def add_sync_run(session: Session, **values) -> None:
    session.add(SyncRun(finished_at=datetime.now(UTC), **values))


def last_run(
    session: Session, provider: str, dataset: str, status: str, covering: tuple[date, date] | None
) -> SyncRun | None:
    query = select(SyncRun).where(
        SyncRun.provider == provider, SyncRun.dataset == dataset, SyncRun.status == status
    )
    if covering:
        query = query.where(SyncRun.start_date <= covering[0], SyncRun.end_date >= covering[1])
    return session.scalars(query.order_by(SyncRun.finished_at.desc()).limit(1)).first()


def count_rows(session: Session) -> dict[str, int]:
    counts = dict(
        session.execute(
            select(SpaceWeatherEvent.category, func.count()).group_by(SpaceWeatherEvent.category)
        ).all()
    )
    counts["solar_image"] = session.scalar(select(func.count()).select_from(SolarImage))
    counts["region_observation"] = session.scalar(
        select(func.count()).select_from(RegionObservation)
    )
    return counts
