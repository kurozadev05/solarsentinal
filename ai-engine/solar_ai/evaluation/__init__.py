"""Forecast verification: scores, uncertainty and a comparison with a no-skill baseline."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def scores(labels, probabilities, threshold: float, climatology: float) -> dict:
    """climatology is the positive rate of the training set, used as the no-skill forecast."""
    labels, probabilities = np.asarray(labels), np.asarray(probabilities)
    predicted = probabilities >= threshold
    tn, fp, fn, tp = (int(n) for n in confusion_matrix(labels, predicted, labels=[0, 1]).ravel())
    both = 0 < labels.sum() < len(labels)
    brier = brier_score_loss(labels, probabilities)
    reference = float(np.mean((climatology - labels) ** 2))
    return {
        "samples": len(labels),
        "positive_share": float(labels.mean()),
        "precision": float(precision_score(labels, predicted, zero_division=0)),
        "recall": float(recall_score(labels, predicted, zero_division=0)),
        "f1": float(f1_score(labels, predicted, zero_division=0)),
        "roc_auc": float(roc_auc_score(labels, probabilities)) if both else None,
        "pr_auc": float(average_precision_score(labels, probabilities)) if both else None,
        "true_skill_statistic": tp / (tp + fn) - fp / (fp + tn) if both else None,
        "brier_score": float(brier),
        "brier_score_of_climatology": reference,
        "brier_skill_score": float(1 - brier / reference) if reference else None,
        "confusion_matrix": {
            "true_negative": tn, "false_positive": fp, "false_negative": fn, "true_positive": tp,
        },
    }  # fmt: skip


def region_intervals(
    labels, probabilities, regions, threshold, climatology, repeats=1000, seed=42
) -> dict:
    """95% intervals from resampling whole regions.

    Rows of one region are nearly copies of each other. Resampling rows would pretend there
    are thousands of independent cases and give intervals that are far too narrow.
    """
    rng = np.random.default_rng(seed)
    labels, probabilities = np.asarray(labels), np.asarray(probabilities)
    members = list(pd.Series(np.arange(len(labels))).groupby(np.asarray(regions)).indices.values())
    names = ("precision", "recall", "f1", "roc_auc", "pr_auc", "true_skill_statistic",
             "brier_score", "brier_skill_score")  # fmt: skip
    draws = []
    for _ in range(repeats):
        chosen = np.concatenate([members[i] for i in rng.integers(0, len(members), len(members))])
        result = scores(labels[chosen], probabilities[chosen], threshold, climatology)
        draws.append([np.nan if result[n] is None else result[n] for n in names])
    low, high = np.nanpercentile(np.array(draws, dtype=float), [2.5, 97.5], axis=0)
    return {
        n: [round(float(a), 3), round(float(b), 3)]
        for n, a, b in zip(names, low, high, strict=True)
    }
