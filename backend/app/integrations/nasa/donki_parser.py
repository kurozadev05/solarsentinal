"""Turn DONKI records into events. Nothing is guessed: what NASA leaves out stays None."""

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime

LOCATION = re.compile(r"^([NS])(\d{1,2})([EW])(\d{1,3})$")
FLARE_CLASS = re.compile(r"^[ABCMX]\d+(\.\d+)?$")


class InvalidRecord(ValueError):
    """The record lacks what is needed to identify it or place it in time."""


@dataclass
class Event:
    category: str
    source_event_id: str
    event_time: datetime
    source_url: str | None
    details: dict
    payload: dict
    issues: list[str] = field(default_factory=list)

    @property
    def quality(self) -> str:
        return "partial" if self.issues else "complete"


def parse_time(text: str | None) -> datetime | None:
    """DONKI writes 2021-10-28T15:17Z. All its times are UTC."""
    if not text:
        return None
    try:
        time = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return time.replace(tzinfo=UTC) if time.tzinfo is None else time.astimezone(UTC)


def _iso(time: datetime | None) -> str | None:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ") if time else None


def parse_location(text: str | None) -> dict | None:
    """S26W04 to degrees, north and west positive (heliographic Stonyhurst)."""
    match = LOCATION.match((text or "").strip())
    if not match:
        return None
    north, latitude, east_west, longitude = match.groups()
    return {
        "latitude_deg": int(latitude) * (1 if north == "N" else -1),
        "longitude_deg": int(longitude) * (1 if east_west == "W" else -1),
    }


def _common(record: dict) -> dict:
    return {
        "instruments": [i.get("displayName") for i in record.get("instruments") or []],
        "linked_event_ids": [e.get("activityID") for e in record.get("linkedEvents") or []],
        "note": record.get("note") or None,
        "version": record.get("versionId"),
        "submitted_at": _iso(parse_time(record.get("submissionTime"))),
    }


def _flare(r: dict) -> tuple[str, str, dict]:
    return (
        r.get("flrID"),
        r.get("peakTime") or r.get("beginTime"),
        {
            "flare_class": r.get("classType"),
            "begin": _iso(parse_time(r.get("beginTime"))),
            "peak": _iso(parse_time(r.get("peakTime"))),
            "end": _iso(parse_time(r.get("endTime"))),
            "location": r.get("sourceLocation") or None,
            "position": parse_location(r.get("sourceLocation")),
            "active_region": r.get("activeRegionNum") or None,
        },
    )


def _analysis(a: dict) -> dict:
    """Values of one CME analysis. Direction and width come from a cone fitted by analysts."""
    return {
        "speed_km_s": a.get("speed"),
        "half_width_deg": a.get("halfAngle"),
        "latitude_deg": a.get("latitude"),
        "longitude_deg": a.get("longitude"),
        "speed_type": a.get("type"),
        "time_at_21_5_solar_radii": _iso(parse_time(a.get("time21_5"))),
        "most_accurate": a.get("isMostAccurate"),
        "feature": a.get("featureCode"),
        "technique": a.get("measurementTechnique"),
        "url": a.get("link"),
    }


def _cme(r: dict) -> tuple[str, str, dict]:
    analyses = r.get("cmeAnalyses") or []
    preferred = [a for a in analyses if a.get("isMostAccurate")] or analyses
    # Prefer the leading edge (LE) over the shock (SH) when both were measured.
    preferred.sort(key=lambda a: a.get("featureCode") != "LE")
    best = preferred[0] if preferred else None
    runs = sorted(
        (best or {}).get("enlilList") or [], key=lambda run: run.get("modelCompletionTime") or ""
    )
    arrival = runs[-1].get("estimatedShockArrivalTime") if runs else None
    return (
        r.get("activityID"),
        r.get("startTime"),
        {
            "location": r.get("sourceLocation") or None,
            "position": parse_location(r.get("sourceLocation")),
            "active_region": r.get("activeRegionNum") or None,
            "keywords": r.get("generalNoteKeywords") or [],
            "analysis": _analysis(best) if best else None,
            "modelled_earth_arrival": _iso(parse_time(arrival)),
        },
    )


def _cme_analysis(r: dict) -> tuple[str, str, dict]:
    # DONKI gives analyses no ID. Its page number plus the measured feature identifies one.
    page = re.search(r"/CMEAnalysis/(\d+)", r.get("link") or "")
    cme = r.get("associatedCMEID")
    identifier = f"{cme}/analysis-{page[1]}-{r.get('featureCode')}" if cme and page else None
    return (
        identifier,
        r.get("associatedCMEstartTime") or r.get("time21_5"),
        {
            "cme_id": cme,
            **_analysis(r),
        },
    )


def _storm(r: dict) -> tuple[str, str, dict]:
    readings = [
        {
            "kp": k.get("kpIndex"),
            "observed_at": _iso(parse_time(k.get("observedTime"))),
            "source": k.get("source"),
        }
        for k in r.get("allKpIndex") or []
    ]
    return (
        r.get("gstID"),
        r.get("startTime"),
        {
            "kp_readings": readings,
            "kp_max": max((k["kp"] for k in readings if k["kp"] is not None), default=None),
        },
    )


def _particles(r: dict) -> tuple[str, str, dict]:
    return r.get("sepID"), r.get("eventTime"), {}


def _shock(r: dict) -> tuple[str, str, dict]:
    return r.get("activityID"), r.get("eventTime"), {"location": r.get("location")}


def _notification(r: dict) -> tuple[str, str, dict]:
    body = (r.get("messageBody") or "").strip()
    return (
        r.get("messageID"),
        r.get("messageIssueTime"),
        {
            "message_type": r.get("messageType"),
            "message": body or None,
        },
    )


PARSERS = {
    "flare": _flare,
    "cme": _cme,
    "cme_analysis": _cme_analysis,
    "geomagnetic_storm": _storm,
    "solar_particle_event": _particles,
    "interplanetary_shock": _shock,
    "notification": _notification,
}
# Values a reader expects. Without one, the event is kept and marked partial.
EXPECTED = {
    "flare": ["flare_class", "peak", "end", "position", "active_region"],
    "cme": ["analysis", "position"],
    "cme_analysis": ["speed_km_s", "half_width_deg", "latitude_deg", "longitude_deg"],
    "geomagnetic_storm": ["kp_max"],
    "solar_particle_event": ["instruments"],
    "interplanetary_shock": ["location"],
    "notification": ["message"],
}


def parse_record(category: str, record: dict) -> Event:
    if not isinstance(record, dict):
        raise InvalidRecord("record is not an object")
    identifier, time_text, details = PARSERS[category](record)
    time = parse_time(time_text)
    if not identifier:
        raise InvalidRecord("record has no ID")
    if time is None:
        raise InvalidRecord(f"{identifier}: missing or unreadable time {time_text!r}")
    details = {**details, **_common(record)}
    issues = [f"{name} not reported" for name in EXPECTED[category] if not details.get(name)]
    flare_class = details.get("flare_class")
    if flare_class and not FLARE_CLASS.match(flare_class):
        issues.append(f"unusual flare class {flare_class!r}")
    return Event(
        category=category,
        source_event_id=identifier,
        event_time=time,
        source_url=record.get("link") or record.get("messageURL"),
        details=details,
        payload=record,
        issues=issues,
    )
