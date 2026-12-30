"""NOAA live data. The answers are labelled fixtures; no test contacts NOAA."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import live
from app.infrastructure.ai_client import AIServiceError
from app.integrations.nasa.provider_http import ProviderError
from app.integrations.noaa import swpc_parser as parser
from app.integrations.noaa.datasets import DATASETS
from app.main import app
from app.services import data_scheduler, live_data_manager
from tests.conftest import FIXTURES

client = TestClient(app)
PATHS = {
    "xray": "/api/live/xray",
    "solar-wind": "/api/live/solar-wind",
    "magnetic-field": "/api/live/solar-wind/magnetic-field",
    "kp-index": "/api/live/kp-index",
    "alerts": "/api/live/alerts",
    "solar-regions": "/api/live/solar-regions",
    "radio-flux": "/api/live/radio-flux",
    "flare-probabilities": "/api/live/flare-probabilities",
}


class Clock:
    now_value = datetime(2026, 12, 20, 22, 10, tzinfo=UTC)

    @classmethod
    def now(cls, _=None):
        return cls.now_value

    fromisoformat = staticmethod(datetime.fromisoformat)


@pytest.fixture
def clock(nasa, monkeypatch):
    class Local(Clock):
        pass

    monkeypatch.setattr(live_data_manager, "datetime", Local)
    return Local


def fixture_file(name: str) -> bytes:
    return (FIXTURES / "noaa" / name).read_bytes()


@pytest.mark.parametrize("name", DATASETS)
def test_every_dataset_reports_units_source_and_times(clock, name):
    body = client.get(PATHS[name]).json()
    assert body["status"] == "fresh"
    assert body["items"]
    assert body["source"]["url"].startswith("https://services.swpc.noaa.gov/")
    assert body["retrieved_at"] == "2026-12-20T22:10:00Z"
    assert body["observed_at"].endswith("Z")
    assert body["units"] == DATASETS[name].units
    assert all(item["time"].endswith("Z") for item in body["items"])


def test_values_match_the_file(clock):
    xray = client.get(PATHS["xray"]).json()["items"][-1]
    assert (xray["long_w_m2"], xray["flare_class"]) == (1.02e-07, "B1.0")
    assert xray["satellite"] == "GOES-18"
    kp = client.get(PATHS["kp-index"]).json()
    assert kp["observed_at"] == "2026-12-20T21:00:00Z"  # not the forecast's last time
    alert = client.get(PATHS["alerts"]).json()["items"][0]
    assert alert["headline"] == "WATCH: Geomagnetic Storm Category G1 Predicted"
    assert client.get(PATHS["radio-flux"]).json()["items"][-1]["flux_sfu"] == 82


def test_only_the_active_spacecraft_is_used(clock):
    items = client.get(PATHS["solar-wind"]).json()["items"]
    assert {item["spacecraft"] for item in items} == {"SOLAR1"}
    assert [item["time"] for item in items] == ["2026-12-20T22:04:00Z", "2026-12-20T22:05:00Z"]
    assert items[-1]["speed_km_s"] == 331.9
    assert client.get(PATHS["magnetic-field"]).json()["items"][-1]["bz_gsm_nt"] == -2.32


def test_regions_get_full_numbers_and_west_positive_positions(clock):
    items = client.get(PATHS["solar-regions"]).json()["items"]
    assert [item["active_region"] for item in items] == [14592, 14593, 14594]
    assert items[1]["position"] == {"latitude_deg": -17, "longitude_deg": 12}
    assert items[1]["noaa_forecast_percent"] == {"c": 15, "m": 1, "x": 1}
    assert items[2]["area_microhemispheres"] is None


def test_missing_values_stay_missing():
    rows = json.loads(fixture_file("rtsw_mag_1m.json"))
    rows[1] |= {"bt": -9999, "bz_gsm": None}
    row = parser.parse_magnetic_field(json.dumps(rows).encode())[0]
    assert (row["bt_nt"], row["bz_gsm_nt"]) == (None, None)
    rows[1] |= {"bt": 4.69, "overall_quality": 1}
    assert parser.parse_magnetic_field(json.dumps(rows).encode())[0]["bt_nt"] is None


@pytest.mark.parametrize(
    "content",
    [b"<html>", b"[]", b'{"a": 1}', b'[["time_tag", "Kp"], ["2026-12-20", 1]]', b'[{"x": 1}]'],
)
def test_changed_formats_are_refused(content):
    for dataset in DATASETS.values():
        with pytest.raises(ProviderError):
            dataset.parse(content)


@pytest.mark.parametrize(
    ("flux", "expected"),
    [(1.4e-6, "C1.4"), (9.96e-6, "C9.9"), (1e-5, "M1.0"), (2.3e-3, "X23.0"), (5e-9, "A0.5")],
)
def test_flare_class(flux, expected):
    assert parser.flare_class(flux) == expected


def test_unchanged_files_are_not_sent_again(clock, nasa):
    answer = httpx.Response(200, content=fixture_file("alerts.json"), headers={"etag": '"v1"'})
    nasa["answers"]["alerts.json"] = [answer, httpx.Response(304)]
    first = client.get(PATHS["alerts"]).json()
    client.get(PATHS["alerts"])
    assert len(nasa["calls"]) == 1  # the interval is respected
    clock.now_value += timedelta(minutes=2)
    manager = live_data_manager.get_live_data()
    assert manager.due() == ["alerts"]
    manager.refresh("alerts")
    assert nasa["headers"]["alerts.json"]["If-None-Match"] == '"v1"'
    second = client.get(PATHS["alerts"]).json()
    assert second["items"] == first["items"]
    assert second["retrieved_at"] == first["retrieved_at"]
    assert second["checked_at"] > first["checked_at"]


def test_failures_keep_old_data_and_back_off(clock, nasa):
    client.get(PATHS["solar-wind"])
    nasa["answers"]["rtsw_wind_1m.json"] = httpx.Response(503)
    manager = live_data_manager.get_live_data()
    pauses = []
    for _ in range(5):
        clock.now_value = manager.states["solar-wind"].next_update_at
        manager.states["solar-wind"].wanted_at = clock.now_value
        assert "solar-wind" in manager.due()
        manager.refresh("solar-wind")
        pauses.append(manager.states["solar-wind"].next_update_at - clock.now_value)
    assert [p.total_seconds() for p in pauses] == [120, 240, 480, 900, 900]
    body = client.get(PATHS["solar-wind"]).json()
    assert body["status"] == "stale"
    assert "503" in body["last_error"]
    assert body["items"][-1]["speed_km_s"] == 331.9


def test_no_data_is_an_error_and_is_not_asked_again_at_once(clock, nasa):
    nasa["answers"]["xrays-1-day.json"] = httpx.ConnectError("down")
    response = client.get(PATHS["xray"])
    assert response.status_code == 503
    assert "GOES X-ray flux is unavailable" in response.json()["detail"]
    calls = len(nasa["calls"])
    assert client.get(PATHS["xray"]).status_code == 503
    assert len(nasa["calls"]) == calls


def test_data_survives_a_restart(clock, nasa):
    client.get(PATHS["xray"])
    live_data_manager.get_live_data.cache_clear()
    nasa["answers"]["xrays-1-day.json"] = httpx.ConnectError("down")
    body = client.get(PATHS["xray"]).json()
    assert body["items"][-1]["flare_class"] == "B1.0"
    assert body["checked_at"] is None


def test_scheduler_polls_only_what_is_looked_at(clock, nasa, monkeypatch):
    monkeypatch.setattr(data_scheduler, "TICK_SECONDS", 0.01)
    client.get(PATHS["kp-index"])
    clock.now_value += timedelta(minutes=5)

    async def run():
        task = asyncio.create_task(data_scheduler.run_scheduler())
        await asyncio.sleep(0.3)
        clock.now_value += timedelta(hours=1)  # nobody looks any more
        await asyncio.sleep(0.2)
        task.cancel()

    asyncio.run(run())
    assert [name for name, _ in nasa["calls"]] == ["noaa-planetary-k-index-forecast.json"] * 2


def test_status_contacts_nobody(clock, nasa):
    body = client.get("/api/live/status").json()
    assert {item["status"] for item in body["items"]} == {"unavailable"}
    assert nasa["calls"] == []


def test_ai_prediction_is_never_made_from_noaa_data(clock, nasa, monkeypatch):
    features = ["hed_area", "sharp_USFLUX"]
    monkeypatch.setattr(
        live, "call_ai", lambda *_: {"features": features, "is_24_hour_forecast": False}
    )
    body = client.get("/api/live/ai-prediction").json()
    assert body["available"] is False
    assert "hed_area" in body["missing_inputs"]
    assert "probability" not in json.dumps(body)
    assert nasa["calls"] == []

    def fail(*_):
        raise AIServiceError("The AI service is not running", None)

    monkeypatch.setattr(live, "call_ai", fail)
    assert client.get("/api/live/ai-prediction").json()["reasons"] == [
        "The AI service is not running"
    ]
