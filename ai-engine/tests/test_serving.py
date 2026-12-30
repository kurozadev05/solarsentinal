"""API behaviour. Uses a small real model trained here on synthetic numbers."""

import hashlib
import json

import joblib
import numpy as np
import pandas as pd
import pytest
import sklearn
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from solar_ai.config import ROOT
from solar_ai.features import FEATURES
from solar_ai.serving.main import app

EXAMPLE = json.loads((ROOT / "examples/predict_request.json").read_text("utf-8"))
JSON = {"Content-Type": "application/json"}
TRAINED_AT = "2026-01-02T03:04:05+00:00"


@pytest.fixture
def files(tmp_path, monkeypatch):
    """A complete, consistent set of model files."""
    rng = np.random.default_rng(0)
    center = np.array([EXAMPLE[name] for name in FEATURES])
    x = pd.DataFrame(center * rng.uniform(0.5, 1.5, (200, len(FEATURES))), columns=FEATURES)
    y = (x["hed_energy"] > center[0]).astype(int)
    model = make_pipeline(StandardScaler(), LogisticRegression()).fit(x, y)
    path = tmp_path / "solar_flare_model.joblib"
    joblib.dump(model, path)
    save(
        tmp_path / "model_metadata.json",
        trained_at=TRAINED_AT,
        target="source_class_m_or_x",
        question="M/X rather than C?",
        is_24_hour_forecast=False,
        selected_model="logistic_regression",
        decision_threshold=0.4,
        split={"method": "test"},
        dataset={"file": "synthetic"},
        model_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        versions={"scikit-learn": sklearn.__version__},
    )
    ranges = {name: [float(x[name].min()), float(x[name].max())] for name in FEATURES}
    save(tmp_path / "feature_schema.json", features=FEATURES, training_range=ranges)
    models = {"logistic_regression": {"test": {"recall": 0.5}}}
    save(tmp_path / "evaluation_report.json", trained_at=TRAINED_AT, models=models)
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path))
    monkeypatch.setenv("REPORT_DIR", str(tmp_path))
    return tmp_path


def save(path, **content):
    path.write_text(json.dumps(content))


def change(path, **content):
    save(path, **(json.loads(path.read_text()) | content))


def get(path):
    with TestClient(app) as client:
        return client.get(path)


def post(body):
    with TestClient(app) as client:
        if isinstance(body, str):
            return client.post("/predict", content=body, headers=JSON)
        return client.post("/predict", json=body)


def test_health_and_model_info(files):
    health = get("/health").json()
    assert health["status"] == "ok" and health["model_loaded"] is True
    assert health["model_version"].startswith("source_class_m_or_x-20260102-")
    assert health["live_observations_connected"] is False
    info = get("/model-info").json()
    assert info["features"] == FEATURES
    assert info["algorithm"] == "logistic_regression"
    assert info["evaluation"] == {"test": {"recall": 0.5}}
    assert info["model_version"] == health["model_version"]


def test_prediction_is_the_saved_models_own_output(files):
    model = joblib.load(files / "solar_flare_model.joblib")
    probabilities = set()
    for factor in (0.6, 1.0, 1.4):
        body = EXAMPLE | {"hed_energy": EXAMPLE["hed_energy"] * factor}
        expected = model.predict_proba(pd.DataFrame([body])[FEATURES])[0, 1]
        # Reversed names prove that the service, not the caller, controls the order.
        result = post(dict(reversed(body.items()))).json()
        assert result["positive_class_probability"] == pytest.approx(expected)
        assert result["predicted_class"] == int(expected >= 0.4)
        assert result["input_validation"]["status"] == "valid"
        assert "No live solar data" in result["notice"]
        probabilities.add(result["positive_class_probability"])
    assert len(probabilities) == 3


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"hed_energy": None}, "must be a number"),
        ({"hed_energy": "3.8e22"}, "must be a number"),
        ({"hed_energy": True}, "must be a number"),
        ({"hed_energy": -1.0}, "impossible value or wrong unit"),
        ({"sharp_shrgt45": 150.0}, "impossible value or wrong unit"),
        ({"active_region": 12673}, "not a feature of this model"),
    ],
)
def test_invalid_input_is_rejected(files, changes, problem):
    response = post(EXAMPLE | changes)
    assert response.status_code == 422
    validation = response.json()["input_validation"]
    assert validation["status"] == "invalid"
    (error,) = validation["errors"]
    assert error["field"] == next(iter(changes)) and problem in error["problem"]
    assert "positive_class_probability" not in response.text


@pytest.mark.parametrize("name", FEATURES)
def test_every_feature_is_required(files, name):
    response = post({k: v for k, v in EXAMPLE.items() if k != name})
    assert response.status_code == 422
    assert response.json()["input_validation"]["errors"] == [
        {"field": name, "problem": "required, but not given"}
    ]


def test_nan_and_broken_json_are_rejected(files):
    body = json.dumps(EXAMPLE | {"hed_energy": float("nan")})
    assert post(body).json()["input_validation"]["errors"] == [
        {"field": "hed_energy", "problem": "must be a finite number"}
    ]
    for broken, problem in (("{oops", "not valid JSON"), ("[1]", "must be a JSON object")):
        response = post(broken)
        assert response.status_code == 422
        (error,) = response.json()["input_validation"]["errors"]
        assert error["field"] == "body" and problem in error["problem"]


def test_values_outside_the_training_range_are_flagged(files):
    result = post(EXAMPLE | {"hed_energy": EXAMPLE["hed_energy"] * 50}).json()
    assert result["input_validation"] == {
        "status": "valid_with_warnings",
        "outside_training_range": ["hed_energy"],
    }


def _delete_model(files):
    (files / "solar_flare_model.joblib").unlink()


def _corrupt_model(files):
    (files / "solar_flare_model.joblib").write_bytes(b"not the trained model")


def _other_library(files):
    change(files / "model_metadata.json", versions={"scikit-learn": "0.1"})


def _other_order(files):
    change(files / "feature_schema.json", features=FEATURES[::-1])


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        (_delete_model, "not found"),
        (_corrupt_model, "does not match"),
        (_other_library, "scikit-learn 0.1"),
        (_other_order, "different features"),
    ],
)
def test_without_a_valid_model_there_is_no_prediction(files, damage, reason):
    damage(files)
    health = get("/health")
    assert health.status_code == 200 and health.json()["status"] == "degraded"
    assert health.json()["model_loaded"] is False and reason in health.json()["problem"]
    for response in (post(EXAMPLE), get("/model-info")):
        assert response.status_code == 503 and reason in response.json()["detail"]
    assert get("/health/ready").json() == {"status": "no_model"}


def test_scores_of_another_training_run_are_not_shown(files):
    change(files / "evaluation_report.json", trained_at="2020-01-01T00:00:00+00:00")
    assert get("/model-info").json()["evaluation"] is None


def test_backend_readiness_requires_a_forecast_model(files):
    assert get("/health/live").json() == {"status": "ok"}
    response = get("/health/ready")
    assert (response.status_code, response.json()["status"]) == (503, "model_is_not_a_forecast")
    change(files / "model_metadata.json", is_24_hour_forecast=True, target="target_m_24h")
    assert get("/health/ready").status_code == 200
    assert "within 24 hours" in post(EXAMPLE).json()["positive_class_label"]


@pytest.mark.skipif(
    not (ROOT / "artifacts/solar_flare_model.joblib").exists(), reason="no trained model"
)
def test_the_real_trained_model_loads_and_predicts():
    assert get("/health").json()["model_loaded"] is True, get("/health").json()["problem"]
    assert 0 <= post(EXAMPLE).json()["positive_class_probability"] <= 1


def test_explanation_adds_up_to_the_forest_score(files):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.impute import SimpleImputer

    rng = np.random.default_rng(1)
    center = np.array([EXAMPLE[name] for name in FEATURES])
    x = pd.DataFrame(center * rng.uniform(0.5, 1.5, (200, len(FEATURES))), columns=FEATURES)
    y = (x["hed_energy"] > center[0]).astype(int)
    forest = make_pipeline(SimpleImputer(), RandomForestClassifier(20, random_state=0))
    model = CalibratedClassifierCV(forest, ensemble=False, cv=3).fit(x, y)
    path = files / "solar_flare_model.joblib"
    joblib.dump(model, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    change(files / "model_metadata.json", model_sha256=digest)

    body = EXAMPLE | {"hed_energy": EXAMPLE["hed_energy"] * 1.4}
    with TestClient(app) as client:
        result = client.post("/explain", json=body).json()
    raw = model.calibrated_classifiers_[0].estimator.predict_proba(pd.DataFrame([body])[FEATURES])
    assert result["score"] == pytest.approx(raw[0, 1], abs=1e-6)
    assert result["contributions"][0]["feature"] == "hed_energy"
    assert result["contributions"][0]["contribution"] > 0
