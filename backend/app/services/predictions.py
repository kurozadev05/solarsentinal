"""Score one observed region with the AI service."""

from datetime import UTC, datetime

from app.domain.observations import assess
from app.infrastructure.ai_client import AIServiceError, call_ai
from app.infrastructure.snapshot import load_snapshot


class RegionNotFound(LookupError):
    pass


class InputsUnavailable(RuntimeError):
    """The region lacks measurements that the model needs."""


def predict_region(number: int) -> dict:
    regions = load_snapshot()["regions"]
    region = next((r for r in regions if r["active_region"] == number), None)
    if region is None:
        raise RegionNotFound(f"Region {number} is not in the snapshot.")
    observation = region["observation"]
    quality = assess(observation, datetime.now(UTC))
    if not quality.usable:
        reason = (
            f"missing inputs: {', '.join(quality.missing_inputs)}"
            if quality.missing_inputs
            else "the dataset has no magnetic measurements for it"
        )
        raise InputsUnavailable(f"Region {number} cannot be scored: {reason}.")

    measurements = observation["measurements"]
    prediction = call_ai("POST", "/predict", measurements)
    model = call_ai("GET", "/model-info")
    try:
        explanation = call_ai("POST", "/explain", measurements)
    except AIServiceError:
        explanation = None  # the prediction stands without it, and the client says so
    test_start = model["training"]["test"]["from"]
    unseen = datetime.fromisoformat(observation["observed_at"]) >= datetime.fromisoformat(
        test_start
    )
    return {
        "active_region": number,
        "observed_at": observation["observed_at"],
        "data_quality": quality,
        "in_unseen_test_period": unseen,
        "prediction": prediction,
        "explanation": explanation,
    }
