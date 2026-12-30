"""Live data in memory, with a copy in the database so that it survives a restart.

Reading waits for a provider only when there is nothing to show. data_scheduler refreshes what
is being looked at. After a failure the last real data stays, marked stale when it gets old.
"""

import logging
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from sqlalchemy.exc import SQLAlchemyError

from app.infrastructure.tables import LiveDataset
from app.integrations.nasa.provider_http import ProviderError, fetch
from app.integrations.nasa.repository import open_session
from app.integrations.noaa.datasets import DATASETS, NoaaSettings
from app.integrations.noaa.swpc_parser import NAME

log = logging.getLogger("uvicorn.error")
LONGEST_PAUSE = timedelta(minutes=15)


@dataclass
class State:
    rows: list[dict] = field(default_factory=list)
    retrieved_at: datetime | None = None
    checked_at: datetime | None = None  # last answer, including "not modified"
    next_update_at: datetime | None = None
    last_error: str | None = None
    failures: int = 0
    wanted_at: datetime | None = None
    validators: dict[str, str] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)


class LiveDataManager:
    def __init__(self) -> None:
        self.settings = NoaaSettings()
        self.states = {name: State() for name in DATASETS}
        self._restore()

    def url(self, name: str) -> str:
        return self.settings.swpc_base_url + DATASETS[name].path

    def interval(self, name: str) -> timedelta:
        return DATASETS[name].interval * self.settings.live_interval_factor

    def read(self, name: str) -> State:
        """Return the current state and note that somebody is interested in it."""
        state = self.states[name]
        state.wanted_at = datetime.now(UTC)
        if not state.rows and self._is_due(state):
            self.refresh(name)
        return state

    def is_idle(self, state: State) -> bool:
        limit = timedelta(minutes=self.settings.live_idle_minutes)
        return state.wanted_at is None or datetime.now(UTC) - state.wanted_at > limit

    @staticmethod
    def _is_due(state: State) -> bool:
        return state.next_update_at is None or datetime.now(UTC) >= state.next_update_at

    def due(self) -> list[str]:
        """Datasets that somebody is looking at and whose waiting time is over."""
        return [n for n, s in self.states.items() if not self.is_idle(s) and self._is_due(s)]

    def freshness(self, name: str) -> str:
        """fresh, stale or unavailable, judged by the age of the newest observation."""
        state, limit = self.states[name], DATASETS[name].stale_after
        if not state.rows:
            return "unavailable"
        if limit is None:  # messages: what matters is that we asked recently
            limit, newest = 5 * self.interval(name), state.checked_at
        else:
            newest = self.observed_at(name)
        return "fresh" if newest and datetime.now(UTC) - newest <= limit else "stale"

    def observed_at(self, name: str) -> datetime | None:
        """Time of the newest row that holds a value and is not a forecast."""
        value = next(iter(DATASETS[name].units), None)
        for row in reversed(self.states[name].rows):
            if row.get("kind") != "predicted" and (value is None or row.get(value) is not None):
                return datetime.fromisoformat(row["time"])
        return None

    def refresh(self, name: str) -> None:
        """Ask the provider once. Failures are recorded and never raised."""
        state = self.states[name]
        with state.lock:
            if not self._is_due(state):
                return  # another request did it while we waited
            try:
                response = fetch(NAME, self.url(name), headers=state.validators)
                now = datetime.now(UTC)
                if response.status_code != 304:
                    state.rows = DATASETS[name].parse(response.content)
                    state.retrieved_at = now
                    pairs = (("etag", "If-None-Match"), ("last-modified", "If-Modified-Since"))
                    state.validators = {
                        condition: response.headers[header]
                        for header, condition in pairs
                        if header in response.headers
                    }
                    self._store(name)
                state.failures, state.last_error, state.checked_at = 0, None, now
                state.next_update_at = now + self.interval(name)
            except ProviderError as error:
                state.failures += 1
                state.last_error = str(error)
                pause = min(self.interval(name) * 2**state.failures, LONGEST_PAUSE)
                state.next_update_at = datetime.now(UTC) + max(pause, self.interval(name))
                log.warning("live data %s: %s", name, error)

    def _store(self, name: str) -> None:
        state = self.states[name]
        try:
            with open_session() as session, session.begin():
                session.merge(
                    LiveDataset(
                        name=name,
                        source_url=self.url(name),
                        rows=state.rows,
                        retrieved_at=state.retrieved_at,
                    )
                )
        except SQLAlchemyError as error:
            log.warning("live data %s is not stored: %s", name, type(error).__name__)

    def _restore(self) -> None:
        try:
            with open_session() as session:
                for name, state in self.states.items():
                    if saved := session.get(LiveDataset, name):
                        state.rows, state.retrieved_at = saved.rows, saved.retrieved_at
        except SQLAlchemyError:
            log.warning("live data starts empty: the database cannot be read")


@lru_cache
def get_live_data() -> LiveDataManager:
    return LiveDataManager()
