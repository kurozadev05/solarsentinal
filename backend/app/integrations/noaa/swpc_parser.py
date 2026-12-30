"""Validate SWPC files. The formats are those served in December 2026.

NOAA changed several of them on 31 March 2026 and removed products/solar-wind on 30 April 2026
(Service Change Notice 26-21). A missing column raises ProviderError; a missing or impossible
value becomes None. Nothing is filled in.
"""

import json
import math
import re
from datetime import UTC, datetime

from app.integrations.nasa.donki_parser import parse_location
from app.integrations.nasa.provider_http import ProviderError

NAME = "NOAA SWPC"
HEADLINE = re.compile(
    r"^\s*((?:EXTENDED |CONTINUED |CANCEL )?(?:WATCH|WARNING|ALERT|SUMMARY)\b.*?:.+?)\s*$", re.M
)
FLARE_LETTERS = [("X", 1e-4), ("M", 1e-5), ("C", 1e-6), ("B", 1e-7), ("A", 1e-8)]


def load(content: bytes, required: set[str]) -> list[dict]:
    """Parse a file and check that every record has the columns we rely on."""
    try:
        # Some SWPC files have contained stray NUL bytes.
        rows = json.loads(content.replace(b"\x00", b""))
    except ValueError as error:
        raise ProviderError(f"{NAME}: the file is not valid JSON") from error
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ProviderError(f"{NAME}: the file format has changed (expected a list of records)")
    if not rows:
        raise ProviderError(f"{NAME}: the file is empty")
    if missing := {name for name in required if not any(name in row for row in rows)}:
        names = ", ".join(sorted(missing))
        raise ProviderError(f"{NAME}: the file format has changed (missing: {names})")
    return rows


def utc(text) -> str | None:
    """SWPC times are UTC, usually without saying so."""
    try:
        time = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    time = time.replace(tzinfo=UTC) if time.tzinfo is None else time.astimezone(UTC)
    return time.strftime("%Y-%m-%dT%H:%M:%SZ")


def number(value, low: float, high: float) -> float | None:
    """A finite number in a wide plausible range. SWPC marks gaps with null or -9999."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) and low <= result <= high else None


def flare_class(flux: float | None) -> str | None:
    """Class of a long-band X-ray flux in W/m2, such as C1.4. Derived by us."""
    if flux is None:
        return None
    for letter, base in FLARE_LETTERS:
        if flux >= base:
            # Truncated, not rounded: 9.96e-6 is still C9.9 and not C10.
            return f"{letter}{math.floor(flux / base * 10 + 1e-9) / 10:.1f}"
    return f"A{flux / 1e-8:.1f}"


def parse_xray(content: bytes) -> list[dict]:
    rows: dict[str, dict] = {}
    for r in load(content, {"time_tag", "energy", "flux", "satellite"}):
        time = utc(r["time_tag"])
        band = {"0.1-0.8nm": "long_w_m2", "0.05-0.4nm": "short_w_m2"}.get(r.get("energy"))
        if not time or not band:
            continue
        row = rows.setdefault(
            time, {"time": time, "long_w_m2": None, "short_w_m2": None, "satellite": None}
        )
        row[band] = number(r.get("flux"), 1e-10, 1)
        row["satellite"] = f"GOES-{r.get('satellite')}"
    for row in rows.values():
        row["flare_class"] = flare_class(row["long_w_m2"])
    return [rows[time] for time in sorted(rows)]


def _solar_wind(content: bytes, columns: dict[str, tuple[str, float, float]]) -> list[dict]:
    """The files mix several spacecraft. Only the one that NOAA marks active is used."""
    records = load(content, {"time_tag", "active", "source", *(c[0] for c in columns.values())})
    rows = {}
    for r in records:
        time = utc(r["time_tag"])
        if r.get("active") is not True or not time:
            continue
        good = r.get("overall_quality") in (0, None)
        values = {
            name: number(r.get(column), low, high) if good else None
            for name, (column, low, high) in columns.items()
        }
        rows[time] = {"time": time, **values, "spacecraft": r.get("source")}
    if not rows:
        raise ProviderError(f"{NAME}: no spacecraft is marked active in the solar wind file")
    return [rows[time] for time in sorted(rows)]


def parse_wind(content: bytes) -> list[dict]:
    return _solar_wind(
        content,
        {
            "speed_km_s": ("proton_speed", 100, 4000),
            "density_per_cm3": ("proton_density", 0, 1000),
            "temperature_k": ("proton_temperature", 100, 1e8),
        },
    )


def parse_magnetic_field(content: bytes) -> list[dict]:
    return _solar_wind(content, {"bt_nt": ("bt", 0, 500), "bz_gsm_nt": ("bz_gsm", -500, 500)})


def parse_kp(content: bytes) -> list[dict]:
    """Three-hour values: observed, estimated for the current period, and NOAA's forecast."""
    rows = []
    for r in load(content, {"time_tag", "kp", "observed"}):
        time, kp = utc(r["time_tag"]), number(r.get("kp"), 0, 9)
        if time and kp is not None and r.get("observed") in ("observed", "estimated", "predicted"):
            rows.append(
                {"time": time, "kp": kp, "kind": r["observed"], "noaa_scale": r.get("noaa_scale")}
            )
    return sorted(rows, key=lambda row: row["time"])


def parse_alerts(content: bytes) -> list[dict]:
    rows = {}
    for r in load(content, {"product_id", "issue_datetime", "message"}):
        time = utc(r["issue_datetime"])
        message = str(r.get("message") or "").replace("\r\n", "\n").strip()
        if not time or not message:
            continue
        found = HEADLINE.search(message)
        first = next(line for line in message.splitlines() if line.strip())
        identifier = f"{r['product_id']}/{r['issue_datetime']}"
        rows[identifier] = {
            "id": identifier,
            "time": time,
            "headline": found[1] if found else first,
            "message": message,
        }
    return sorted(rows.values(), key=lambda row: row["time"])


def parse_regions(content: bytes) -> list[dict]:
    """Regions of the newest day in the file."""
    records = load(content, {"observed_date", "region", "location", "area"})
    newest = max(str(r["observed_date"]) for r in records if r.get("observed_date"))
    rows = {}
    for r in records:
        region = number(r.get("region"), 1, 99999)
        if str(r.get("observed_date")) != newest or region is None:
            continue
        # NOAA writes 4593 for region 14593. The longitude column counts east as positive,
        # against the usual convention, so the position is read from the text: S17W12.
        full = int(region) + (10000 if region < 10000 else 0)
        rows[full] = {
            "time": utc(newest),
            "active_region": full,
            "location": r.get("location"),
            "position": parse_location(r.get("location")),
            "area_microhemispheres": number(r.get("area"), 0, 100000),
            "sunspots": number(r.get("number_spots"), 0, 1000),
            "spot_class": r.get("spot_class"),
            "magnetic_class": r.get("mag_class"),
            "noaa_forecast_percent": {
                letter: number(r.get(f"{letter}_flare_probability"), 0, 100) for letter in "cmx"
            },
        }
    return [rows[key] for key in sorted(rows)]


def parse_radio_flux(content: bytes) -> list[dict]:
    rows = [
        {"time": utc(r["time_tag"]), "flux_sfu": number(r.get("flux"), 30, 2000)}
        for r in load(content, {"time_tag", "flux", "frequency"})
        if r.get("frequency") == 2800
    ]
    return sorted((r for r in rows if r["time"]), key=lambda row: row["time"])


def parse_probabilities(content: bytes) -> list[dict]:
    """NOAA forecasters' chance of at least one flare anywhere on the disk, in percent."""
    needed = {f"{letter}_class_{day}_day" for letter in "cmx" for day in (1, 2, 3)}
    rows = []
    for r in load(content, {"date", *needed}):
        if time := utc(r["date"]):
            rows.append({"time": time, **{name: number(r.get(name), 0, 100) for name in needed}})
    return sorted(rows, key=lambda row: row["time"])
