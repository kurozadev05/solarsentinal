"""The SWPC files in use. All paths were read successfully on 20 or 21 December 2026."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.integrations.noaa import swpc_parser as parser


class NoaaSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    swpc_base_url: str = "https://services.swpc.noaa.gov"
    # Multiplies every interval below: 2 polls half as often.
    live_interval_factor: float = 1
    # Polling stops when nobody has looked at the data for this long.
    live_idle_minutes: float = 10


@dataclass(frozen=True)
class Dataset:
    path: str
    interval: timedelta
    parse: Callable[[bytes], list[dict]]
    title: str
    units: dict[str, str] = field(default_factory=dict)
    # Older than this, the newest observation is called stale. None: the file lists messages,
    # and a quiet period without new ones is normal.
    stale_after: timedelta | None = None


DATASETS = {
    "xray": Dataset(
        "/json/goes/primary/xrays-1-day.json",
        timedelta(seconds=60),
        parser.parse_xray,
        "GOES X-ray flux",
        {"long_w_m2": "W/m2 (0.1-0.8 nm)", "short_w_m2": "W/m2 (0.05-0.4 nm)"},
        timedelta(minutes=15),
    ),
    "solar-wind": Dataset(
        "/json/rtsw/rtsw_wind_1m.json",
        timedelta(seconds=60),
        parser.parse_wind,
        "Real-time solar wind",
        {"speed_km_s": "km/s", "density_per_cm3": "protons/cm3", "temperature_k": "K"},
        timedelta(minutes=20),
    ),
    "magnetic-field": Dataset(
        "/json/rtsw/rtsw_mag_1m.json",
        timedelta(seconds=60),
        parser.parse_magnetic_field,
        "Interplanetary magnetic field",
        {"bt_nt": "nT", "bz_gsm_nt": "nT (GSM)"},
        timedelta(minutes=20),
    ),
    "kp-index": Dataset(
        "/products/noaa-planetary-k-index-forecast.json",
        timedelta(minutes=5),
        parser.parse_kp,
        "Planetary K index, observed and forecast",
        {"kp": "0 to 9"},
        timedelta(hours=7),  # periods last 3 hours and are named by their start
    ),
    "alerts": Dataset(
        "/products/alerts.json", timedelta(minutes=2), parser.parse_alerts, "Alerts and warnings"
    ),
    "solar-regions": Dataset(
        "/json/solar_regions.json",
        timedelta(minutes=30),
        parser.parse_regions,
        "Active regions",
        {"area_microhemispheres": "millionths of the visible hemisphere"},
        timedelta(hours=48),
    ),
    "radio-flux": Dataset(
        "/json/f107_cm_flux.json",
        timedelta(minutes=30),
        parser.parse_radio_flux,
        "Solar radio flux at 10.7 cm",
        {"flux_sfu": "sfu"},
        timedelta(hours=36),
    ),
    "flare-probabilities": Dataset(
        "/json/solar_probabilities.json",
        timedelta(hours=1),
        parser.parse_probabilities,
        "Flare probabilities by NOAA forecasters",
        {"c_class_1_day": "%", "m_class_1_day": "%", "x_class_1_day": "%"},
        timedelta(hours=72),
    ),
}
