"""Database tables. Change them only together with a migration in backend/migrations."""

from datetime import UTC, date, datetime

from sqlalchemy import JSON, DateTime, Index, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UtcDateTime(TypeDecorator):
    """Refuses times without a zone and always returns UTC, on SQLite as well."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("time without a zone")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: UtcDateTime, dict: JSON, list: JSON}


class SpaceWeatherEvent(Base):
    """One event or message from a provider. The provider's own ID makes it unique."""

    __tablename__ = "space_weather_events"
    __table_args__ = (
        UniqueConstraint("source", "category", "source_event_id"),
        Index("ix_events_category_time", "category", "event_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(40))
    source_event_id: Mapped[str] = mapped_column(String(200))
    event_time: Mapped[datetime]
    source_url: Mapped[str | None] = mapped_column(String(500))
    details: Mapped[dict]
    payload: Mapped[dict]  # the record exactly as received
    quality: Mapped[str] = mapped_column(String(20))
    issues: Mapped[list]
    first_retrieved_at: Mapped[datetime]
    retrieved_at: Mapped[datetime]


class SolarImage(Base):
    """An observed image. The file itself is cached on disk, not in the database."""

    __tablename__ = "solar_images"
    __table_args__ = (
        UniqueConstraint("source", "source_image_id"),
        Index("ix_images_instrument_time", "instrument_key", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    source_image_id: Mapped[str] = mapped_column(String(40))
    instrument_key: Mapped[str] = mapped_column(String(40))
    observed_at: Mapped[datetime]
    geometry: Mapped[dict]
    payload: Mapped[dict]
    quality: Mapped[str] = mapped_column(String(20))
    retrieved_at: Mapped[datetime]


class RegionObservation(Base):
    """SHARP parameters of one magnetic patch at one time."""

    __tablename__ = "region_observations"
    __table_args__ = (UniqueConstraint("series", "patch_number", "observed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    series: Mapped[str] = mapped_column(String(60))
    patch_number: Mapped[int]
    active_regions: Mapped[list]
    observed_at: Mapped[datetime]
    source_time: Mapped[str] = mapped_column(String(40))  # original T_REC, in TAI
    measurements: Mapped[dict]
    position: Mapped[dict | None]
    payload: Mapped[dict]
    quality: Mapped[str] = mapped_column(String(20))
    issues: Mapped[list]
    retrieved_at: Mapped[datetime]


class SyncRun(Base):
    """One attempt to fetch a range of days from a provider."""

    __tablename__ = "sync_runs"
    __table_args__ = (Index("ix_sync_runs_dataset", "provider", "dataset", "finished_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(40))
    dataset: Mapped[str] = mapped_column(String(40))
    start_date: Mapped[date]
    end_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(20))
    records: Mapped[int]
    rejected: Mapped[int]
    error: Mapped[str | None] = mapped_column(String(500))
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime]


class LiveDataset(Base):
    """The last good copy of one live file. Overwritten by each new version."""

    __tablename__ = "live_datasets"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    source_url: Mapped[str] = mapped_column(String(300))
    rows: Mapped[list]
    retrieved_at: Mapped[datetime]
