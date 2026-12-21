"""Load the trained model with everything needed to use it correctly, and predict.

Loading fails with a clear reason if the files do not belong together. Nothing here has a
fallback value: without a valid model there is no prediction.
"""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import joblib
import pandas as pd
import sklearn

from solar_ai.features import FEATURES

# target name: (meaning of class 1, meaning of class 0)
CLASS_LABELS = {
    "source_class_m_or_x": ("M-class or X-class flare", "C-class flare"),
    **{
        f"target_{letter.lower()}_24h": (
            f"{letter}-class or stronger flare starts within 24 hours",
            f"no {letter}-class or stronger flare starts within 24 hours",
        )
        for letter in "CMX"
    },
}


class ModelError(RuntimeError):
    """The model files are missing, damaged or do not belong together."""


@dataclass(frozen=True)
class LoadedModel:
    estimator: object
    metadata: dict
    training_range: dict[str, list[float]]
    evaluation: dict | None

    @property
    def version(self) -> str:
        """Target, training date and file hash: changes whenever the model file changes."""
        date = self.metadata["trained_at"][:10].replace("-", "")
        return f"{self.metadata['target']}-{date}-{self.metadata['model_sha256'][:8]}"

    def predict(self, values: dict[str, float]) -> tuple[int, float]:
        """Return (class, probability of class 1). values must contain every feature."""
        row = pd.DataFrame([[values[name] for name in FEATURES]], columns=FEATURES, dtype=float)
        positive = list(self.estimator.classes_).index(1)
        probability = float(self.estimator.predict_proba(row)[0, positive])
        return int(probability >= self.metadata["decision_threshold"]), probability

    def outside_training_range(self, values: dict[str, float]) -> list[str]:
        return [
            name
            for name, (low, high) in self.training_range.items()
            if not low <= values[name] <= high
        ]


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text("utf-8"))
    except FileNotFoundError:
        raise ModelError(f"{path.name} not found: train a model first") from None
    except ValueError as error:
        raise ModelError(f"{path.name} is not valid JSON: {error}") from None


def load_model(artifact_dir: Path, report_dir: Path) -> LoadedModel:
    metadata = _read(artifact_dir / "model_metadata.json")
    schema = _read(artifact_dir / "feature_schema.json")
    path = artifact_dir / "solar_flare_model.joblib"
    if not path.is_file():
        raise ModelError(f"{path.name} not found: train a model first")
    # Loading a joblib file can run code, so first check that it is the file we trained.
    if sha256(path.read_bytes()).hexdigest() != metadata["model_sha256"]:
        raise ModelError(f"{path.name} does not match model_metadata.json: train again")
    trained_with = metadata["versions"]["scikit-learn"]
    if trained_with != sklearn.__version__:
        raise ModelError(
            f"trained with scikit-learn {trained_with}, but {sklearn.__version__} is installed"
        )
    if metadata["target"] not in CLASS_LABELS:
        raise ModelError(f"unknown target {metadata['target']!r}")
    estimator = joblib.load(path)
    if not schema["features"] == FEATURES == list(estimator.feature_names_in_):
        raise ModelError("the model, feature_schema.json and the code expect different features")

    report_path = report_dir / "evaluation_report.json"
    report = _read(report_path) if report_path.is_file() else None
    # Never show the scores of another training run.
    if report and report["trained_at"] != metadata["trained_at"]:
        report = None
    evaluation = report and report["models"][metadata["selected_model"]]
    return LoadedModel(estimator, metadata, schema["training_range"], evaluation)
