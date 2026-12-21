"""Load a processed dataset for one target and split it by time and region."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from solar_ai.features import FEATURES, build_features

REGION, TIME = "active_region", "observation_time_utc"
MIN_REGIONS = {"train": 10, "test": 5}  # regions required in each class


class DatasetError(RuntimeError):
    """The dataset cannot support this target."""


@dataclass(frozen=True)
class Target:
    file: str
    column: str
    is_forecast: bool
    question: str


def _forecast(letter: str) -> Target:
    question = f"Will this region start a flare of class {letter} or stronger within 24 hours?"
    return Target("labelled_dataset.csv", f"target_{letter.lower()}_24h", True, question)


TARGETS = {
    "target_m_24h": _forecast("M"),
    "target_c_24h": _forecast("C"),
    "target_x_24h": _forecast("X"),
    "source_class_m_or_x": Target(
        "cleaned_observations.csv",
        "source_flare_class",
        False,
        "Given that this region is about to flare, is the flare M/X-class rather than C-class?",
    ),
}


def load(processed_dir: Path, name: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """Return (rows, features, labels) for the named target."""
    target = TARGETS[name]
    path = processed_dir / target.file
    if not path.exists():
        raise DatasetError(
            f"{path.name} does not exist, so '{name}' has no labels. Run: "
            "python -m data.download_goes, then python -m preprocessing.pipeline"
        )
    rows = pd.read_csv(path, parse_dates=[TIME])
    required = [REGION, TIME, target.column, *FEATURES]
    if missing := [c for c in required if c not in rows]:
        raise DatasetError(f"{path.name} lacks columns: {missing}")
    rows = rows[rows[target.column].notna()].reset_index(drop=True)  # uncertain labels
    if target.is_forecast:
        labels = rows[target.column].astype(int)
    else:
        labels = rows[target.column].isin(["M", "X"]).astype(int)
    return rows, build_features(rows), labels.rename("label")


def chronological_region_split(rows: pd.DataFrame, test_share: float = 0.25):
    """Return boolean masks (train, test). The latest regions form the test set.

    No region is in both. Training regions still being observed when the test period starts
    are left out, so all training data is older than all test data.
    """
    span = rows.groupby(REGION)[TIME].agg(["min", "max"]).sort_values("min", kind="stable")
    test_regions = span.index[int(len(span) * (1 - test_share)) :]
    boundary = span.loc[test_regions, "min"].min()
    train_regions = span.index[span["max"] < boundary]
    return rows[REGION].isin(train_regions), rows[REGION].isin(test_regions)


def require_enough_regions(rows, labels, train, test) -> None:
    for part, mask in (("train", train), ("test", test)):
        for value in (0, 1):
            count = rows.loc[mask & (labels == value), REGION].nunique()
            if count < MIN_REGIONS[part]:
                raise DatasetError(
                    f"{part} set has only {count} regions with label {value}; "
                    f"at least {MIN_REGIONS[part]} are needed for a meaningful result"
                )
