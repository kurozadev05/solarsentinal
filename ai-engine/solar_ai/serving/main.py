"""HTTP service for the trained model. Port 8001:

    uvicorn solar_ai.serving.main:app --port 8001

It scores the measurements it is given. It has no connection to live SHARP data.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from solar_ai.config import Settings
from solar_ai.explainability import NotExplainable, explain
from solar_ai.features import FEATURES
from solar_ai.inference import CLASS_LABELS, LoadedModel, ModelError, load_model
from solar_ai.serving.schemas import (
    Contribution,
    Explanation,
    Health,
    InputValidation,
    ModelInfo,
    Prediction,
    PredictionRequest,
)

log = logging.getLogger("uvicorn.error")

NOTICE = "Computed only from the values in this request. No live solar data is connected."
NOT_A_FORECAST = (
    " This model assumes that a flare is coming. It does not say whether or when one will happen."
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the model once. Without one, start anyway and explain the problem."""
    settings = Settings()
    app.state.model, app.state.problem = None, None
    try:
        app.state.model = load_model(
            settings.resolve(settings.artifact_dir), settings.resolve(settings.report_dir)
        )
        log.info("model loaded: %s", app.state.model.version)
    except ModelError as error:
        app.state.problem = str(error)
        log.error("no model loaded: %s", error)
    yield


app = FastAPI(title="Solar Sentinel AI", version="0.2.0", lifespan=lifespan)


def require_model(request: Request) -> LoadedModel:
    if request.app.state.model is None:
        detail = f"No model is loaded: {request.app.state.problem}"
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail)
    return request.app.state.model


def describe(error: dict) -> dict[str, str]:
    """Turn one validation error into a field name and a sentence."""
    field = ".".join(str(part) for part in error["loc"] if part != "body") or "body"
    if error["type"] == "json_invalid":
        field = "body"  # the location is only a character position
    problem = {
        "missing": "required, but not given",
        "extra_forbidden": "not a feature of this model",
        "json_invalid": "the body is not valid JSON",
        "model_attributes_type": "must be a JSON object, sent as Content-Type: application/json",
        "finite_number": "must be a finite number",
        "float_type": "must be a number",
    }.get(error["type"])
    if error["type"] in ("greater_than_equal", "less_than_equal"):
        problem = f"{error['msg']}: impossible value or wrong unit"
    return {"field": field, "problem": problem or error["msg"]}


@app.exception_handler(RequestValidationError)
def invalid_input(_: Request, error: RequestValidationError) -> JSONResponse:
    errors = [describe(e) for e in error.errors()]
    return JSONResponse(
        {
            "detail": f"Input rejected: {len(errors)} problem(s). No prediction was made.",
            "input_validation": {"status": "invalid", "errors": errors},
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


@app.get("/health", tags=["health"])
def health(request: Request) -> Health:
    model = request.app.state.model
    return Health(
        status="ok" if model else "degraded",
        model_loaded=model is not None,
        model_version=model.version if model else None,
        problem=request.app.state.problem,
    )


@app.get("/health/live", tags=["health"])
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready(request: Request, response: Response) -> dict[str, str]:
    """Used by the backend: 503 until a 24-hour forecast model is loaded."""
    model = request.app.state.model
    if model and model.metadata["is_24_hour_forecast"]:
        return {"status": "ok"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "model_is_not_a_forecast" if model else "no_model"}


@app.get("/model-info", tags=["model"])
def model_info(request: Request) -> ModelInfo:
    model = require_model(request)
    metadata = model.metadata
    positive, negative = CLASS_LABELS[metadata["target"]]
    return ModelInfo(
        model_version=model.version,
        algorithm=metadata["selected_model"],
        target=metadata["target"],
        target_description=metadata["question"],
        is_24_hour_forecast=metadata["is_24_hour_forecast"],
        classes={"0": negative, "1": positive},
        decision_threshold=metadata["decision_threshold"],
        features=FEATURES,
        training={
            "trained_at": metadata["trained_at"],
            "dataset": metadata["dataset"],
            **metadata["split"],
        },
        evaluation=model.evaluation,
        evaluation_note="Scores on later, unseen regions."
        if model.evaluation
        else "No evaluation report from this training run was found.",
    )


@app.post(
    "/predict",
    tags=["model"],
    responses={422: {"description": "Input rejected"}, 503: {"description": "No model loaded"}},
)
def predict(request: Request, body: PredictionRequest) -> Prediction:
    model = require_model(request)
    values = body.model_dump()
    predicted, probability = model.predict(values)
    unusual = model.outside_training_range(values)
    labels = CLASS_LABELS[model.metadata["target"]]
    forecast = model.metadata["is_24_hour_forecast"]
    return Prediction(
        predicted_class=predicted,
        predicted_label=labels[0] if predicted else labels[1],
        positive_class_probability=probability,
        positive_class_label=labels[0],
        decision_threshold=model.metadata["decision_threshold"],
        target_description=model.metadata["question"],
        model_version=model.version,
        input_validation=InputValidation(
            status="valid_with_warnings" if unusual else "valid", outside_training_range=unusual
        ),
        notice=NOTICE if forecast else NOTICE + NOT_A_FORECAST,
    )


@app.post(
    "/explain",
    tags=["model"],
    responses={
        422: {"description": "Input rejected"},
        501: {"description": "This kind of model has no explanation"},
        503: {"description": "No model loaded"},
    },
)
def explain_prediction(request: Request, body: PredictionRequest) -> Explanation:
    """SHAP values for one input, strongest first."""
    model = require_model(request)
    values = body.model_dump()
    try:
        baseline, contributions = explain(model.estimator, values)
    except NotExplainable as error:
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, str(error)) from error
    ordered = sorted(contributions.items(), key=lambda item: -abs(item[1]))
    return Explanation(
        model_version=model.version,
        baseline_score=baseline,
        score=baseline + sum(contributions.values()),
        contributions=[
            Contribution(feature=name, value=values[name], contribution=share)
            for name, share in ordered
        ],
        note="Scores are before calibration, so they differ from the probability. "
        "Contributions describe this model, not the cause of flares.",
    )
