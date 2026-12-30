"""NASA providers, storage and endpoints. All answers come from tests/fixtures: test data."""

from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.api.nasa import regions as regions_api
from app.infrastructure.ai_client import AIServiceError
from app.infrastructure.tables import RegionObservation, SolarImage, SpaceWeatherEvent, SyncRun
from app.integrations.nasa import donki_client, jsoc_service, repository
from app.integrations.nasa.donki_parser import InvalidRecord, parse_location, parse_record
from app.integrations.nasa.provider_http import ProviderError, fetch_json
from app.main import app

client = TestClient(app, raise_server_exceptions=False)
OCT = "start_date=2021-10-26&end_date=2021-10-29"


def get(path):
    return client.get(f"/api/nasa{path}")


def age_all_runs(**delta):
    """Pretend that every request happened earlier."""
    with repository.open_session() as session, session.begin():
        for run in session.scalars(select(SyncRun)):
            session.execute(
                update(SyncRun)
                .where(SyncRun.id == run.id)
                .values(finished_at=run.finished_at - timedelta(**delta))
            )


def count(table):
    with repository.open_session() as session:
        return session.scalar(select(func.count()).select_from(table))


# --- requests -----------------------------------------------------------------------------


def test_temporary_errors_are_retried_with_growing_waits(nasa):
    nasa["answers"]["FLR"] = [
        httpx.Response(503),
        httpx.ReadTimeout("slow"),
        httpx.Response(200, json=[]),
    ]
    assert fetch_json("X", "https://x.test/FLR") == []
    first, second = nasa["waits"]
    assert 0.7 < first < 1.3 and 1.4 < second < 2.6


def test_rate_limit_uses_the_wait_the_server_asks_for(nasa):
    limited = httpx.Response(429, headers={"retry-after": "7"})
    nasa["answers"]["FLR"] = [limited, httpx.Response(200, json=[])]
    fetch_json("X", "https://x.test/FLR")
    assert nasa["waits"] == [7]


@pytest.mark.parametrize(
    ("answer", "message", "calls"),
    [
        (httpx.Response(500), "HTTP 500", 3),
        (httpx.Response(400), "HTTP 400", 1),
        (httpx.Response(301, headers={"location": "https://new.test"}), "moved to", 1),
        (httpx.Response(200, html="<html>Announcements"), "not JSON", 1),
        (httpx.ConnectError("refused"), "connection failed", 3),
    ],
)
def test_failures_are_explained(nasa, answer, message, calls):
    nasa["answers"]["FLR"] = answer
    with pytest.raises(ProviderError, match=message):
        fetch_json("X", "https://x.test/FLR")
    assert len(nasa["calls"]) == calls


def test_empty_body_means_no_records(nasa):
    nasa["answers"]["FLR"] = httpx.Response(200, content=b"")
    assert donki_client.get_records("flare", date(2026, 12, 14), date(2026, 12, 21)) == []


def test_long_ranges_are_split_without_gap_or_overlap():
    parts = list(donki_client.split_range(date(2026, 1, 1), date(2026, 3, 15)))
    assert parts[0][0] == date(2026, 1, 1) and parts[-1][1] == date(2026, 3, 15)
    for (_, end), (start, _) in zip(parts, parts[1:], strict=False):
        assert start == end + timedelta(days=1)
    assert all((end - start).days < 30 for start, end in parts)


# --- parsing ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [("S26W04", (-26, 4)), ("N20E90", (20, -90)), ("", None), (None, None), ("SOMEWHERE", None)],
)
def test_locations(text, expected):
    position = parse_location(text)
    assert (position and tuple(position.values())) == expected


def test_records_without_id_or_time_are_refused():
    with pytest.raises(InvalidRecord, match="no ID"):
        parse_record("flare", {"peakTime": "2021-10-28T15:35Z"})
    with pytest.raises(InvalidRecord, match="unreadable time"):
        parse_record("flare", {"flrID": "a", "peakTime": "yesterday"})


# --- events: storage and endpoints --------------------------------------------------------


def test_flares_keep_ids_times_and_missing_values(nasa):
    body = get(f"/flares?{OCT}").json()
    assert body["total"] == 8 and body["sync"]["status"] == "fresh"
    assert "DONKI" in body["source"]["title"]
    flares = {f["details"]["flare_class"]: f for f in body["items"]}
    strongest = flares["X1.0"]
    assert strongest["source_event_id"] == "2021-10-28T15:17:00-FLR-001"
    assert strongest["event_time"] == "2021-10-28T15:35:00Z"
    assert strongest["details"]["position"] == {"latitude_deg": -26, "longitude_deg": 4}
    assert strongest["details"]["active_region"] == 12887
    # NASA gave no end time for this one. It stays empty and the event says so.
    assert flares["C1.1"]["details"]["end"] is None
    assert flares["C1.1"]["quality"] == "partial" and "end not reported" in flares["C1.1"]["issues"]


def test_original_record_is_stored(nasa):
    get(f"/flares?{OCT}")
    with repository.open_session() as session:
        row = session.scalar(
            select(SpaceWeatherEvent).where(
                SpaceWeatherEvent.source_event_id == "2021-10-28T15:17:00-FLR-001"
            )
        )
    assert row.payload["classType"] == "X1.0" and row.source == "donki"


def test_filters_and_pages(nasa):
    assert get(f"/flares?{OCT}&min_class=M").json()["total"] == 6
    assert get(f"/flares?{OCT}&min_class=X").json()["total"] == 1
    assert get(f"/flares?{OCT}&active_region=12891").json()["total"] == 4
    ids, cursor = [], "0"
    while cursor is not None:
        page = get(f"/flares?{OCT}&limit=3&cursor={cursor}").json()
        ids += [item["source_event_id"] for item in page["items"]]
        cursor = page["next_cursor"]
    assert len(ids) == len(set(ids)) == 8


def test_no_duplicates_and_updates_are_applied(nasa):
    get(f"/flares?{OCT}")
    age_all_runs(days=60)
    changed = donki_client.get_records("flare", date(2021, 10, 26), date(2021, 10, 29))
    changed[6]["classType"] = "X1.1"
    nasa["answers"]["FLR"] = httpx.Response(200, json=changed + changed)
    body = get(f"/flares?{OCT}&min_class=X").json()
    assert count(SpaceWeatherEvent) == 8
    assert [f["details"]["flare_class"] for f in body["items"]] == ["X1.1"]


def test_stored_days_are_not_fetched_again(nasa):
    get(f"/flares?{OCT}")
    get(f"/flares?{OCT}")
    get("/flares?start_date=2021-10-27&end_date=2021-10-28")  # inside the stored range
    assert len(nasa["calls"]) == 1


def test_failure_after_success_shows_old_data_marked_stale(nasa):
    get(f"/flares?{OCT}")
    age_all_runs(days=60)
    nasa["answers"]["FLR"] = httpx.Response(500)
    body = get(f"/flares?{OCT}").json()
    assert body["total"] == 8 and body["sync"]["status"] == "stale"
    assert "HTTP 500" in body["sync"]["error"]
    before = len(nasa["calls"])
    get(f"/flares?{OCT}")  # within the pause after a failure
    assert len(nasa["calls"]) == before


def test_failure_without_stored_data_is_an_error_not_an_empty_list(nasa):
    nasa["answers"]["FLR"] = httpx.Response(500)
    response = get(f"/flares?{OCT}")
    assert response.status_code == 502 and "HTTP 500" in response.json()["detail"]
    assert "items" not in response.json()


def test_no_events_is_a_normal_answer(nasa):
    nasa["answers"]["FLR"] = httpx.Response(200, json=[])
    body = get("/flares").json()
    assert body["items"] == [] and body["sync"]["status"] == "fresh"


def test_unusable_records_are_counted(nasa):
    nasa["answers"]["FLR"] = httpx.Response(200, json=[{"flrID": None}])
    get(f"/flares?{OCT}")
    flare = next(i for i in get("/sync-status").json()["items"] if i["dataset"] == "flare")
    assert flare["last_success"]["rejected"] == 1 and flare["last_success"]["records"] == 0


def test_cme_uses_the_reported_analysis(nasa):
    (cme,) = get(f"/cmes?{OCT}").json()["items"]
    analysis = cme["details"]["analysis"]
    assert (analysis["speed_km_s"], analysis["half_width_deg"]) == (1109, 49)
    assert (analysis["latitude_deg"], analysis["longitude_deg"]) == (-17, 0)
    assert analysis["feature"] == "LE"
    assert cme["details"]["modelled_earth_arrival"] == "2021-10-30T16:54:00Z"
    assert get(f"/cmes?{OCT}&min_speed_km_s=2000").json()["total"] == 0


@pytest.mark.parametrize(
    ("path", "days", "identifier"),
    [
        ("cme-analysis", OCT, "2021-10-28T01:23:00-CME-001/analysis-18095-LE"),
        (
            "geomagnetic-storms",
            "start_date=2024-05-10&end_date=2024-05-12&min_kp=8",
            "2024-05-10T15:00:00-GST-001",
        ),
        ("solar-particles", OCT, "2021-10-28T16:16:00-SEP-001"),
        (
            "interplanetary-shocks",
            "start_date=2021-10-30&end_date=2021-11-01&location=stereo a",
            "2021-10-30T12:00:00-IPS-001",
        ),
        ("notifications", f"{OCT}&message_type=FLR", "20211028-AL-001"),
    ],
)
def test_other_event_endpoints(nasa, path, days, identifier):
    (item,) = get(f"/{path}?{days}").json()["items"]
    assert item["source_event_id"] == identifier


@pytest.mark.parametrize(
    "query",
    [
        "start_date=2021-10-29&end_date=2021-10-26",
        "start_date=2020-01-01&end_date=2021-01-01",
        "min_class=Q9",
        "limit=0",
    ],
)
def test_bad_queries_are_refused(nasa, query):
    assert get(f"/flares?{query}").status_code == 422
    assert nasa["calls"] == []


def test_missing_tables_are_explained(nasa, monkeypatch, tmp_path):
    from app.core.config import get_settings
    from app.infrastructure.database import get_engine

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'empty.db'}")
    get_settings.cache_clear()
    get_engine.cache_clear()
    response = get(f"/flares?{OCT}")
    assert response.status_code == 503 and "alembic upgrade head" in response.json()["detail"]


# --- images -------------------------------------------------------------------------------


def test_image_is_found_stored_and_served(nasa):
    path = "/solar-images/closest?instrument=aia-193&time=2021-10-28T15:35:00Z"
    image = get(path).json()
    assert image["observed_at"] == "2021-10-28T15:34:41Z" and image["wavelength"] == "193 Å"
    assert image["geometry"]["solar_radius_px"] == pytest.approx(1610.1163)
    get(path)
    assert count(SolarImage) == 1 and len(nasa["calls"]) == 1  # the second came from storage
    file = image["file_url"].removeprefix("http://testserver")
    for _ in range(2):
        response = client.get(file)
        assert response.status_code == 200 and response.content.startswith(b"\xff\xd8\xff")
    assert [name for name, _ in nasa["calls"]].count("downloadImage") == 1
    listed = get("/solar-images?start_date=2021-10-28&end_date=2021-10-28").json()["items"]
    assert [i["image_id"] for i in listed] == ["138949032"]


def test_distant_image_is_not_passed_off_as_matching(nasa):
    response = get("/solar-images/closest?instrument=aia-193&time=2021-11-05T00:00:00Z")
    assert response.status_code == 404 and "2021-10-28 15:34" in response.json()["detail"]


def test_bad_image_requests(nasa):
    assert get("/solar-images/closest?instrument=hubble").status_code == 422
    assert get("/solar-images/closest?time=2021-10-28T15:35:00").status_code == 422
    assert get("/solar-images/999/file").status_code == 404  # never looked up
    get("/solar-images/closest?instrument=aia-193&time=2021-10-28T15:35:00Z")
    nasa["answers"]["downloadImage"] = httpx.Response(200, html="<html>")
    assert get("/solar-images/138949032/file").status_code == 502


# --- SHARP and the model ------------------------------------------------------------------

MODEL_FEATURES = [
    *("hed_energy", "hed_shear_mean", "hed_uj_mean", "hed_uhc_mean", "hed_gbh_mean"),
    "hed_alp_mean",
    *jsoc_service.FEATURE_OF_KEYWORD.values(),
]


def jsoc_answer(**changes):
    """Invented numbers in JSOC's documented format."""
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
    record = {name: "1.5" for name in jsoc_service.KEYWORDS} | {
        "HARPNUM": "9999",
        "NOAA_ARS": "14001,14002",
        "T_REC": now.strftime("%Y.%m.%d_%H:%M:%S_TAI"),
        "QUALITY": "0x00000000",
    }
    record |= changes
    keywords = [{"name": name, "values": [value]} for name, value in record.items()]
    return httpx.Response(200, json={"status": 0, "count": 1, "keywords": keywords})


def test_tai_conversion():
    assert jsoc_service.tai_to_utc("2021.10.28_00:00:00_TAI").isoformat() == (
        "2021-10-27T23:59:23+00:00"
    )


def test_sharp_is_pending_when_jsoc_does_not_answer(nasa, monkeypatch):
    monkeypatch.setattr(regions_api, "call_ai", lambda *_: {"features": MODEL_FEATURES})
    body = get("/active-regions").json()
    assert body["integration"] == "pending" and body["items"] == []
    assert "JSOC" in body["problem"]
    comparison = body["model_compatibility"]
    assert comparison["compatible"] is False
    assert len(comparison["available"]) == 10 and len(comparison["missing"]) == 6
    assert all(name.startswith("hed_") for name in comparison["missing"])


def test_sharp_values_are_stored_once_and_gaps_stay_empty(nasa, monkeypatch):
    def offline(*_):
        raise AIServiceError("offline", 503)

    monkeypatch.setattr(regions_api, "call_ai", offline)
    nasa["answers"]["jsoc_info"] = jsoc_answer(TOTPOT="MISSING", QUALITY="0x00000400")
    body = get("/active-regions").json()
    (region,) = body["items"]
    assert region["active_regions"] == [14001, 14002]
    assert region["measurements"]["sharp_totpot"] is None and region["quality"] == "partial"
    assert len(region["issues"]) == 2
    assert body["model_compatibility"] is None  # unknown, so nothing is claimed
    age_all_runs(hours=1)
    get("/active-regions")
    assert count(RegionObservation) == 1


def test_sharp_schema_change_is_an_error(nasa):
    nasa["answers"]["jsoc_info"] = httpx.Response(
        200, json={"status": 0, "count": 1, "keywords": [{"name": "HARPNUM", "values": ["1"]}]}
    )
    assert "expected keywords are missing" in get("/active-regions").json()["problem"]


# --- monitoring ---------------------------------------------------------------------------


def test_status_reports_each_provider_separately(nasa):
    states = {p["name"]: p["status"] for p in get("/status").json()["providers"]}
    assert states == {
        "DONKI": "never_requested",
        "Helioviewer": "never_requested",
        "JSOC SHARP": "pending",
    }
    nasa["answers"]["CME"] = httpx.Response(500)
    get(f"/cmes?{OCT}")
    get("/solar-images/closest?instrument=aia-193&time=2021-10-28T15:35:00Z")
    body = get("/status").json()
    states = {p["name"]: p["status"] for p in body["providers"]}
    assert states["DONKI"] == "failing" and states["Helioviewer"] == "ok"
    assert body["stored_records"]["solar_image"] == 1
    nasa["answers"]["getClosestImage"] = httpx.Response(500)
    get("/solar-images/closest?instrument=aia-171&time=2021-10-28T15:35:00Z")
    image_source = get("/status").json()["providers"][1]
    assert image_source["status"] == "failing" and "HTTP 500" in image_source["error"]
    assert image_source["last_success_at"]
