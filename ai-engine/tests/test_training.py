"""Training rules, checked with synthetic data in temporary folders."""

import joblib
import numpy as np
import pandas as pd
import pytest

from data.common import read_json
from solar_ai.features import FEATURES, build_features
from solar_ai.training import train as training
from solar_ai.training.dataset import DatasetError, chronological_region_split, load

T0 = pd.Timestamp("2012-01-01", tz="UTC")
STEP = pd.Timedelta(minutes=36)


def observations(regions=80, rows=6, seed=0):
    """Regions in time order. hed_energy carries the signal, the rest is noise."""
    rng = np.random.default_rng(seed)
    frames = []
    for i in range(regions):
        strong = i % 3 == 0
        frame = pd.DataFrame(rng.normal(size=(rows, len(FEATURES))), columns=FEATURES)
        frame["hed_energy"] += 3 * strong
        frame.insert(0, "active_region", 11000 + i)
        frame.insert(
            1, "observation_time_utc", [T0 + pd.Timedelta(days=i) + STEP * j for j in range(rows)]
        )
        frame["source_flare_class"] = "M" if strong else "C"
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def test_features_exclude_labels_identifiers_and_times():
    words = ("class", "target", "region", "time", "flare", "has_", "minutes")
    assert not [f for f in FEATURES if any(word in f for word in words)]


def test_features_never_use_later_rows_or_other_regions():
    frame = observations(regions=2, rows=3)
    frame.loc[1, "hed_energy"] = None  # earlier value is 36 minutes old: carried forward
    frame.loc[3, "hed_energy"] = None  # first row of a region: nothing to carry
    built = build_features(frame)
    assert built.loc[1, "hed_energy"] == frame.loc[0, "hed_energy"]
    assert np.isnan(built.loc[3, "hed_energy"])
    changed = frame.copy()
    changed.loc[2, FEATURES] = 99.0  # the future changes, the past must not
    pd.testing.assert_frame_equal(built.loc[:1], build_features(changed).loc[:1])
    frame.loc[1:, "observation_time_utc"] += pd.Timedelta(hours=2)
    assert np.isnan(build_features(frame).loc[1, "hed_energy"])  # too old


def test_split_separates_regions_and_time():
    frame = observations()
    # One early region is still observed during the test period, so it must be left out.
    frame.loc[5, "observation_time_utc"] = T0 + pd.Timedelta(days=70)
    train, test = chronological_region_split(frame)
    assert not (train & test).any()
    assert not set(frame[train].active_region) & set(frame[test].active_region)
    assert frame[train].observation_time_utc.max() < frame[test].observation_time_utc.min()
    assert 11000 not in set(frame[train].active_region)


def test_missing_labels_stop_training(tmp_path):
    observations().to_csv(tmp_path / "cleaned_observations.csv", index=False)
    with pytest.raises(DatasetError, match="labelled_dataset.csv does not exist"):
        load(tmp_path, "target_m_24h")


def test_too_few_positive_regions_stop_training(tmp_path):
    frame = observations().assign(source_flare_class="C")
    frame.to_csv(tmp_path / "cleaned_observations.csv", index=False)
    with pytest.raises(DatasetError, match="only 0 regions"):
        training.train("source_class_m_or_x", tmp_path, tmp_path / "a", tmp_path / "r")


def test_training_writes_a_model_that_reproduces_its_report(tmp_path):
    frame = observations()
    frame.to_csv(tmp_path / "cleaned_observations.csv", index=False)
    arguments = ("source_class_m_or_x", tmp_path, tmp_path / "a", tmp_path / "r")
    report = training.train(*arguments)
    metadata = read_json(tmp_path / "a/model_metadata.json")
    assert metadata["is_24_hour_forecast"] is False
    assert (tmp_path / "r/confusion_matrix.png").stat().st_size > 0

    rows, features, labels = load(tmp_path, "source_class_m_or_x")
    _, test = chronological_region_split(rows)
    model = joblib.load(tmp_path / "a/solar_flare_model.joblib")
    alarm = model.predict_proba(features[test])[:, 1] >= report["decision_threshold"]
    matrix = report["models"][report["selected_model"]]["test"]["confusion_matrix"]
    assert (alarm & (labels[test] == 1)).sum() == matrix["true_positive"]
    assert (alarm & (labels[test] == 0)).sum() == matrix["false_positive"]
    assert report["random_forest_feature_importance"][0]["feature"] == "hed_energy"
