from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.domain.observations import assess
from app.infrastructure import ai_client
from app.main import app

client = TestClient(app)
ANSWERS = {
    "/predict": {"positive_class_probability": 0.123456789, "model_version": "v"},
    "/model-info": {"training": {"test": {"from": "2015-12-24T00:00:00+00:00"}}},
    "/explain": {"contributions": []},
}


@pytest.fixture
def ai(monkeypatch):
    """Replace the network. Set ai['fail'] = {path: status or exception}."""
    state = {"fail": {}, "sent": {}}

    def request(method, url, json=None, timeout=None):
        path = httpx.URL(url).path
        state["sent"][path] = json
        failure = state["fail"].get(path)
        if isinstance(failure, Exception):
            raise failure
        if failure:
            return httpx.Response(failure, json={"detail": "broken"})
        return httpx.Response(200, json=ANSWERS[path])

    monkeypatch.setattr(ai_client.httpx, "request", request)
    return state


def test_regions_carry_sources_and_quality():
    body = client.get("/api/v1/active-regions").json()
    regions = {r["active_region"]: r for r in body["items"]}
    assert regions[12887]["data_quality"]["status"] == "complete"
    assert regions[12887]["data_quality"]["stale"] is True
    assert regions[12891]["observation"] is None
    assert regions[12891]["data_quality"]["status"] == "no_measurements"
    for region in regions.values():
        assert region["position"]["source"]["url"].startswith("https://")
        if region["observation"]:
            assert region["observation"]["observed_at"] <= body["snapshot_time"]


def test_flares_are_ordered_and_consistent():
    flares = client.get("/api/v1/flares").json()["items"]
    assert flares == sorted(flares, key=lambda f: f["peak"])
    assert all(f["start"] <= f["peak"] <= f["end"] for f in flares)
    assert [f["flare_class"] for f in flares if f["cme"]] == ["X1.0"]


def test_prediction_passes_the_ai_answer_through_unchanged(ai):
    body = client.get("/api/v1/active-regions/12887/prediction").json()
    assert body["prediction"] == ANSWERS["/predict"]
    assert body["in_unseen_test_period"] is True
    regions = client.get("/api/v1/active-regions").json()["items"]
    assert ai["sent"]["/predict"] == regions[0]["observation"]["measurements"]


def test_no_prediction_without_measurements(ai):
    response = client.get("/api/v1/active-regions/12891/prediction")
    assert response.status_code == 409 and "no magnetic measurements" in response.json()["detail"]
    assert ai["sent"] == {}  # the model was not even asked


@pytest.mark.parametrize(
    ("failure", "status"), [(httpx.ConnectError("refused"), 503), (503, 503), (500, 502)]
)
def test_ai_failure_is_reported_never_replaced(ai, failure, status):
    ai["fail"]["/predict"] = failure
    response = client.get("/api/v1/active-regions/12887/prediction")
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert "probability" not in response.text


def test_missing_explanation_keeps_the_prediction(ai):
    ai["fail"]["/explain"] = 501
    body = client.get("/api/v1/active-regions/12887/prediction").json()
    assert body["explanation"] is None and body["prediction"] == ANSWERS["/predict"]


def test_unknown_region_is_404(ai):
    assert client.get("/api/v1/active-regions/1/prediction").status_code == 404


def test_quality_rules():
    now = datetime(2026, 1, 2, tzinfo=UTC)

    def observed(hours, **measurements):
        return {
            "observed_at": (now - timedelta(hours=hours)).isoformat(),
            "measurements": measurements,
        }

    assert not assess(observed(23, a=1.0), now).stale
    assert assess(observed(25, a=1.0), now).stale
    partial = assess(observed(1, a=1.0, b=None), now)
    assert partial.missing_inputs == ["b"] and not partial.usable
