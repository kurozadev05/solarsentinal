"""Request and response bodies. The request has exactly the features used in training."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

from solar_ai.config import ROOT
from solar_ai.features import FEATURES


def _feature_fields() -> dict:
    """Describe each feature from the dataset's own schema: unit and plausible range.

    The ranges are wide. They reject impossible values and wrong units, not rare ones.
    """
    metadata = ROOT / "data" / "metadata"
    tables = json.loads((metadata / "dataset_schema.json").read_text("utf-8"))["tables"]
    described = json.loads((metadata / "feature_descriptions.json").read_text("utf-8"))["features"]
    text = {(f["dataset"], f["column"]): f["description"] for f in described}
    fields = {}
    for table, prefix in (("hed", "hed"), ("sharp_hed", "sharp")):
        for column, spec in tables[table]["columns"].items():
            name = f"{prefix}_{column.lower()}"
            if name in FEATURES:
                low, high = spec["range"]
                unit = spec["unit"] or "not documented by the source"
                description = f"{text[table, column]}. Unit: {unit}"
                fields[name] = Annotated[
                    float, Field(ge=low, le=high, allow_inf_nan=False, description=description)
                ]
    return {name: fields[name] for name in FEATURES}  # training order; KeyError if one is lost


# strict: "1.5" and true are errors, not numbers. forbid: unknown names are errors.
PredictionRequest = create_model(
    "PredictionRequest",
    __config__=ConfigDict(extra="forbid", strict=True),
    **_feature_fields(),
)


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    model_loaded: bool
    model_version: str | None
    problem: str | None = None
    live_observations_connected: Literal[False] = False

    model_config = ConfigDict(protected_namespaces=())


class ModelInfo(BaseModel):
    model_version: str
    algorithm: str
    target: str
    target_description: str
    is_24_hour_forecast: bool
    classes: dict[str, str]
    decision_threshold: float
    features: list[str]
    training: dict
    evaluation: dict | None
    evaluation_note: str

    model_config = ConfigDict(protected_namespaces=())


class InputValidation(BaseModel):
    status: Literal["valid", "valid_with_warnings"]
    outside_training_range: list[str]


class Contribution(BaseModel):
    feature: str
    value: float
    contribution: float


class Explanation(BaseModel):
    model_version: str
    baseline_score: float
    score: float
    contributions: list[Contribution]
    note: str

    model_config = ConfigDict(protected_namespaces=())


class Prediction(BaseModel):
    predicted_class: Literal[0, 1]
    predicted_label: str
    positive_class_probability: float
    positive_class_label: str
    decision_threshold: float
    target_description: str
    model_version: str
    input_validation: InputValidation
    notice: str

    model_config = ConfigDict(protected_namespaces=())
