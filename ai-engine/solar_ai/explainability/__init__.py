"""SHAP attributions: how each input moved one score. They describe the model, not the Sun."""

from functools import lru_cache

import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestClassifier

from solar_ai.features import FEATURES


class NotExplainable(RuntimeError):
    """No exact explanation is available for this kind of model."""


@lru_cache(maxsize=1)
def _explainer(forest: RandomForestClassifier) -> shap.TreeExplainer:
    return shap.TreeExplainer(forest)


def explain(estimator, values: dict[str, float]) -> tuple[float, dict[str, float]]:
    """Return (baseline, contributions). Their sum is the forest's score before calibration.

    Calibration is monotonic, so a positive contribution always raised the final probability.
    """
    pipeline = estimator.calibrated_classifiers_[0].estimator
    forest = pipeline[-1]
    if not isinstance(forest, RandomForestClassifier):
        raise NotExplainable(f"no explanation is implemented for {type(forest).__name__}")
    row = pd.DataFrame([[values[name] for name in FEATURES]], columns=FEATURES, dtype=float)
    result = _explainer(forest)(pipeline[:-1].transform(row))
    positive = list(forest.classes_).index(1)
    baseline = float(np.ravel(result.base_values)[positive])
    contributions = result.values[0, :, positive]
    return baseline, dict(zip(FEATURES, map(float, contributions), strict=True))
