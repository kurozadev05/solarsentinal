"""Train and evaluate the baseline models.

    python -m solar_ai.training.train                                # M-class within 24 hours
    python -m solar_ai.training.train --target source_class_m_or_x   # see dataset.TARGETS

Logistic regression and random forest are compared by cross-validation on the training
regions only. The test set, made of later regions, is scored once and never used for a choice.
"""

import argparse
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

import joblib
import matplotlib
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import ConfusionMatrixDisplay
from sklearn.model_selection import StratifiedGroupKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from data.common import file_digest, write_json
from solar_ai.evaluation import region_intervals, scores
from solar_ai.features import FEATURES
from solar_ai.training.dataset import (
    REGION,
    TARGETS,
    TIME,
    DatasetError,
    chronological_region_split,
    load,
    require_enough_regions,
)

matplotlib.use("Agg")
from matplotlib import pyplot as plt  # noqa: E402

ROOT = Path(__file__).parents[2]
SEED = 42


def candidates() -> dict:
    """Imputation and scaling are inside each pipeline, so they only ever see training folds."""
    return {
        "logistic_regression": make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            LogisticRegression(class_weight="balanced", C=0.1, max_iter=5000),
        ),
        "random_forest": make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestClassifier(
                n_estimators=300,
                min_samples_leaf=40,  # about one region, against memorizing single regions
                class_weight="balanced_subsample",
                random_state=SEED,
                n_jobs=-1,
            ),
        ),
    }


def importance(model, features: pd.DataFrame, labels: pd.Series) -> list[dict]:
    """Loss of PR-AUC on the test set when one feature is shuffled."""
    result = permutation_importance(
        model, features, labels, scoring="average_precision", n_repeats=10, random_state=SEED
    )
    table = zip(FEATURES, result.importances_mean, result.importances_std, strict=True)
    rows = [
        {"feature": name, "pr_auc_loss": round(float(m), 4), "std": round(float(s), 4)}
        for name, m, s in table
    ]
    return sorted(rows, key=lambda row: -row["pr_auc_loss"])


def error_analysis(rows: pd.DataFrame, labels, probabilities, threshold) -> dict:
    """Count wrong regions, using the last observation of each: the one closest to the flare."""
    table = rows[[REGION, TIME]].assign(label=labels, probability=probabilities)
    if "source_flare_class" in rows:
        table["flare_class"] = rows["source_flare_class"]
    last = table.sort_values(TIME).groupby(REGION).tail(1)
    alarm = last["probability"] >= threshold
    result = {
        "regions": len(last),
        "missed_regions": sorted(last.loc[~alarm & (last["label"] == 1), REGION].tolist()),
        "false_alarm_regions": sorted(last.loc[alarm & (last["label"] == 0), REGION].tolist()),
    }
    if "flare_class" in last:
        result["alarms_by_published_class"] = {
            letter: f"{int(alarm[group.index].sum())} of {len(group)}"
            for letter, group in last.groupby("flare_class")
        }
    return result


def rounded(value):
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    return round(value, 4) if isinstance(value, float) else value


def train(target_name: str, processed: Path, artifacts: Path, reports: Path) -> dict:
    target = TARGETS[target_name]
    rows, features, labels = load(processed, target_name)
    train_mask, test_mask = chronological_region_split(rows)
    require_enough_regions(rows, labels, train_mask, test_mask)
    x_train, y_train = features[train_mask], labels[train_mask]
    x_test, y_test = features[test_mask], labels[test_mask]
    groups = rows.loc[train_mask, REGION]
    climatology = float(y_train.mean())
    # With calibrated probabilities, warning when the risk is above average balances recall
    # against false alarms. It comes from training data only.
    threshold = climatology
    folds = list(
        StratifiedGroupKFold(5, shuffle=True, random_state=SEED).split(x_train, y_train, groups)
    )

    results, fitted = {}, {}
    for name, estimator in candidates().items():
        validation = cross_val_score(
            estimator, x_train, y_train, cv=folds, scoring="average_precision"
        )
        # Class weights distort probabilities. Calibration on held-out training regions
        # turns them back into risks that can be read as percentages.
        model = CalibratedClassifierCV(estimator, method="sigmoid", cv=folds, ensemble=False)
        model.fit(x_train, y_train)
        probabilities = model.predict_proba(x_test)[:, 1]
        fitted[name] = model
        results[name] = {
            "validation_pr_auc_mean": float(validation.mean()),
            "validation_pr_auc_std": float(validation.std()),
            "test": scores(y_test, probabilities, threshold, climatology),
            "test_95_percent_interval_by_region": region_intervals(
                y_test, probabilities, rows.loc[test_mask, REGION], threshold, climatology
            ),
            "errors_at_last_observation": error_analysis(
                rows[test_mask], y_test, probabilities, threshold
            ),
        }
    chosen = max(results, key=lambda name: results[name]["validation_pr_auc_mean"])

    def part(mask) -> dict:
        subset = rows[mask]
        return {
            "rows": len(subset),
            "regions": int(subset[REGION].nunique()),
            "positive_regions": int(subset.loc[labels[mask] == 1, REGION].nunique()),
            "from": subset[TIME].min().isoformat(),
            "to": subset[TIME].max().isoformat(),
        }

    trained_at = datetime.now(UTC).isoformat(timespec="seconds")
    summary = {
        "target": target_name,
        "question": target.question,
        "is_24_hour_forecast": target.is_forecast,
        "selected_model": chosen,
        "decision_threshold": threshold,
        "split": {
            "method": "by region, in time order; the latest 25% of regions are the test set",
            "train": part(train_mask),
            "test": part(test_mask),
            "rows_left_out_at_boundary": int((~train_mask & ~test_mask).sum()),
        },
    }
    report = {
        "trained_at": trained_at,
        **summary,
        "models": results,
        "random_forest_feature_importance": importance(fitted["random_forest"], x_test, y_test),
        "importance_note": "Shows what this model relies on, not what causes flares. Correlated "
        "features share importance, so each can look less important than it is.",
    }
    artifacts.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    model_path = artifacts / "solar_flare_model.joblib"
    joblib.dump(fitted[chosen], model_path, compress=3)
    write_json(
        artifacts / "feature_schema.json",
        {
            "features": FEATURES,
            "dtype": "float",
            "missing_values": "allowed: training median is used",
            "build_with": "solar_ai.features.build_features",
            "training_range": {
                name: [float(x_train[name].min()), float(x_train[name].max())] for name in FEATURES
            },
        },
    )
    metadata = {
        "trained_at": trained_at,
        **summary,
        "model_sha256": file_digest(model_path),
        "dataset": {"file": target.file, "sha256": file_digest(processed / target.file)},
        "random_seed": SEED,
        "versions": {
            "python": platform.python_version(),
            "scikit-learn": sklearn.__version__,
            "pandas": pd.__version__,
        },
    }
    write_json(artifacts / "model_metadata.json", rounded(metadata))
    write_json(reports / "evaluation_report.json", rounded(report))
    plot_confusion(results[chosen]["test"], chosen, reports / "confusion_matrix.png")
    return report


def plot_confusion(result: dict, name: str, path: Path) -> None:
    matrix = result["confusion_matrix"]
    values = pd.DataFrame(
        [
            [matrix["true_negative"], matrix["false_positive"]],
            [matrix["false_negative"], matrix["true_positive"]],
        ]
    )
    display = ConfusionMatrixDisplay(values.to_numpy(), display_labels=["No (0)", "Yes (1)"])
    display.plot(cmap="Blues", colorbar=False, values_format=",d")
    display.ax_.set(
        title=f"{name.replace('_', ' ').capitalize()}, test set (observations)",
        xlabel="Model said",
        ylabel="What happened",
    )
    display.figure_.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(display.figure_)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", choices=TARGETS, default="target_m_24h")
    arguments = parser.parse_args()
    try:
        report = train(
            arguments.target, ROOT / "data/processed", ROOT / "artifacts", ROOT / "reports"
        )
    except DatasetError as error:
        print(f"STOPPED: {error}", file=sys.stderr)
        sys.exit(2)
    print(report["question"])
    if not report["is_24_hour_forecast"]:
        print("NOTE: this is not a 24-hour forecast. It assumes that a flare is coming.")
    print(json.dumps(rounded({"split": report["split"], "models": report["models"]}), indent=1))
    print(f"selected by validation: {report['selected_model']}")
    for row in report["random_forest_feature_importance"][:6]:
        print(f"  {row['feature']:16}{row['pr_auc_loss']:+.4f}")


if __name__ == "__main__":
    main()
