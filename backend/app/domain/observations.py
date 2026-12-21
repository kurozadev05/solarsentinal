"""Observed regions and the rules that decide whether they can be used."""

from dataclasses import dataclass
from datetime import datetime, timedelta

# Flare risk is judged for the next 24 hours, so older measurements describe the past.
STALE_AFTER = timedelta(hours=24)


@dataclass(frozen=True)
class DataQuality:
    status: str  # complete, incomplete or no_measurements
    missing_inputs: list[str]
    age_days: float | None
    stale: bool

    @property
    def usable(self) -> bool:
        return self.status == "complete"


def assess(observation: dict | None, now: datetime) -> DataQuality:
    if observation is None:
        return DataQuality("no_measurements", [], None, True)
    age = now - datetime.fromisoformat(observation["observed_at"])
    missing = [name for name, value in observation["measurements"].items() if value is None]
    return DataQuality(
        status="incomplete" if missing else "complete",
        missing_inputs=missing,
        age_days=round(age / timedelta(days=1), 1),
        stale=age > STALE_AFTER,
    )
