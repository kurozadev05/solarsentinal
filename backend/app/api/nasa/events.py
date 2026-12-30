"""Space-weather events from DONKI. Dates are UTC days, and both ends are included."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.nasa.schemas import EventPage
from app.integrations.nasa import donki_service
from app.integrations.nasa.provider_http import ProviderError

router = APIRouter()
MAX_DAYS = 120


class Range:
    def __init__(
        self,
        start_date: Annotated[date | None, Query(description="Default: 7 days ago")] = None,
        end_date: Annotated[date | None, Query(description="Default: today")] = None,
        limit: Annotated[int, Query(ge=1, le=1000)] = 100,
        cursor: Annotated[int, Query(ge=0, description="next_cursor of the last page")] = 0,
    ):
        today = datetime.now(UTC).date()
        self.end = min(end_date or today, today)
        self.start = start_date or self.end - timedelta(days=7)
        self.limit, self.cursor = limit, cursor
        if self.start > self.end:
            raise HTTPException(422, "start_date is after end_date, or in the future")
        if (self.end - self.start).days >= MAX_DAYS:
            raise HTTPException(422, f"The range is limited to {MAX_DAYS} days")


RangeQuery = Annotated[Range, Depends()]


def _page(category: str, days: Range, keep: Callable[[dict], bool] = lambda _: True) -> EventPage:
    try:
        events, state = donki_service.get_events(category, days.start, days.end)
    except ProviderError as error:
        raise HTTPException(502, f"{error}. Nothing is stored for these days yet.") from error
    events = [event for event in events if keep(event.details)]
    following = days.cursor + days.limit
    return EventPage(
        start_date=days.start,
        end_date=days.end,
        total=len(events),
        items=events[days.cursor : following],
        next_cursor=str(following) if following < len(events) else None,
        source=donki_service.SOURCE,
        sync=state,
    )


@router.get("/flares")
def flares(
    days: RangeQuery,
    min_class: Annotated[str | None, Query(pattern=r"^[ABCMX]\d*(\.\d+)?$")] = None,
    active_region: int | None = None,
) -> EventPage:
    strength = donki_service.flare_strength
    weakest = strength(min_class) if min_class else 0
    return _page(
        "flare",
        days,
        lambda d: (
            strength(d["flare_class"]) >= weakest * 0.999
            and active_region in (None, d["active_region"])
        ),
    )


@router.get("/cmes")
def cmes(days: RangeQuery, min_speed_km_s: float | None = None) -> EventPage:
    def keep(details: dict) -> bool:
        speed = (details["analysis"] or {}).get("speed_km_s")
        return min_speed_km_s is None or (speed is not None and speed >= min_speed_km_s)

    return _page("cme", days, keep)


@router.get("/cme-analysis")
def cme_analysis(
    days: RangeQuery, cme_id: str | None = None, most_accurate_only: bool = False
) -> EventPage:
    return _page(
        "cme_analysis",
        days,
        lambda d: (
            cme_id in (None, d["cme_id"]) and (not most_accurate_only or bool(d["most_accurate"]))
        ),
    )


@router.get("/geomagnetic-storms")
def geomagnetic_storms(days: RangeQuery, min_kp: float | None = None) -> EventPage:
    return _page(
        "geomagnetic_storm",
        days,
        lambda d: min_kp is None or (d["kp_max"] is not None and d["kp_max"] >= min_kp),
    )


@router.get("/solar-particles")
def solar_particles(days: RangeQuery) -> EventPage:
    return _page("solar_particle_event", days)


@router.get("/interplanetary-shocks")
def interplanetary_shocks(days: RangeQuery, location: str | None = None) -> EventPage:
    return _page(
        "interplanetary_shock",
        days,
        lambda d: location is None or (d["location"] or "").lower() == location.lower(),
    )


@router.get("/notifications")
def notifications(days: RangeQuery, message_type: str | None = None) -> EventPage:
    return _page("notification", days, lambda d: message_type in (None, d["message_type"]))
