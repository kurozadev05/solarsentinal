import pytest
from fastapi.testclient import TestClient

from app.api import health
from app.main import app

client = TestClient(app)


def test_live_needs_no_dependencies():
    assert client.get("/health/live").json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("database", "ai", "code", "status"),
    [
        ("ok", "ok", 200, "ok"),
        ("ok", "not_ready", 200, "degraded"),
        ("ok", "unavailable", 200, "degraded"),
        ("unavailable", "ok", 503, "unavailable"),
    ],
)
def test_readiness_policy(monkeypatch, database, ai, code, status):
    monkeypatch.setattr(health, "check_database", lambda: database)
    monkeypatch.setattr(health, "check_ai", lambda: ai)
    response = client.get("/health/ready")
    assert response.status_code == code
    assert response.json() == {"status": status, "checks": {"database": database, "ai": ai}}


def test_errors_are_problem_json():
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["status"] == 404
