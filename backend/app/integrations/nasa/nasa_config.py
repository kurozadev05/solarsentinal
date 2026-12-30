"""Provider settings, from environment variables or backend/.env.

None of these services needs an API key. DONKI left api.nasa.gov, and with it the key, on
30 September 2026: https://ccmc.gsfc.nasa.gov/news/major-updates/
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class NasaSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    donki_base_url: str = "https://ccmc.gsfc.nasa.gov/DONKI-API/get"
    helioviewer_base_url: str = "https://api.helioviewer.org/v2"
    jsoc_base_url: str = "http://jsoc.stanford.edu/cgi-bin/ajax"
    jsoc_sharp_series: str = "hmi.sharp_cea_720s_nrt"

    nasa_timeout_seconds: float = 30
    nasa_max_attempts: int = 3
    # Recent events are still being revised, so they are fetched again after this time.
    nasa_recent_refresh_minutes: int = 5
    # Older days rarely change.
    nasa_archive_refresh_days: int = 30
    # After a failure, wait this long before asking the provider again.
    nasa_failure_pause_seconds: int = 60
    image_cache_dir: Path = Path("cache/images")


@lru_cache
def get_nasa_settings() -> NasaSettings:
    return NasaSettings()
