"""Keep stored data fresh without polling: fetch only when someone asks and it is too old."""

import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from app.integrations.nasa import repository
from app.integrations.nasa.nasa_config import get_nasa_settings
from app.integrations.nasa.provider_http import ProviderError

RECENT_DAYS = 14
# One request at a time per dataset, so parallel page loads do not fetch the same days twice.
_locks: dict[tuple[str, str], threading.Lock] = defaultdict(threading.Lock)


@dataclass
class SyncState:
    """fresh: up to date. stale: real but older data, because the provider failed."""

    status: str
    last_success_at: datetime | None
    error: str | None = None


def _max_age(end: date, today: date) -> timedelta:
    settings = get_nasa_settings()
    if end >= today - timedelta(days=RECENT_DAYS):
        return timedelta(minutes=settings.nasa_recent_refresh_minutes)
    return timedelta(days=settings.nasa_archive_refresh_days)


def ensure_fresh(
    provider: str,
    dataset: str,
    start: date,
    end: date,
    fetch: Callable[[], tuple[int, int]],
) -> SyncState:
    """Call fetch if needed. It stores data and returns (records, rejected records).

    Raises ProviderError only if nothing was ever stored for these days.
    """
    with _locks[provider, dataset]:
        now = datetime.now(UTC)
        with repository.open_session() as session:
            success = repository.last_run(session, provider, dataset, "ok", (start, end))
            failure = repository.last_run(session, provider, dataset, "failed", None)
        if success and now - success.finished_at < _max_age(end, now.date()):
            return SyncState("fresh", success.finished_at)

        pause = timedelta(seconds=get_nasa_settings().nasa_failure_pause_seconds)
        newer = failure and (not success or failure.finished_at > success.finished_at)
        if newer and now - failure.finished_at < pause:
            return _after_failure(success, failure.error or "the last request failed")

        run = dict(
            provider=provider, dataset=dataset, start_date=start, end_date=end, started_at=now
        )
        try:
            records, rejected = fetch()
        except ProviderError as error:
            with repository.open_session() as session, session.begin():
                repository.add_sync_run(
                    session, **run, status="failed", records=0, rejected=0, error=str(error)[:500]
                )
            return _after_failure(success, str(error))
        with repository.open_session() as session, session.begin():
            repository.add_sync_run(
                session, **run, status="ok", records=records, rejected=rejected, error=None
            )
        return SyncState("fresh", datetime.now(UTC))


def record_request(provider: str, dataset: str, day: date, error: str | None) -> None:
    """Log a single lookup, for providers that are not asked for ranges of days."""
    with repository.open_session() as session, session.begin():
        repository.add_sync_run(
            session,
            provider=provider,
            dataset=dataset,
            start_date=day,
            end_date=day,
            started_at=datetime.now(UTC),
            status="failed" if error else "ok",
            records=0 if error else 1,
            rejected=0,
            error=error and error[:500],
        )


def _after_failure(success, error: str) -> SyncState:
    if success is None:
        raise ProviderError(error)
    return SyncState("stale", success.finished_at, error)
