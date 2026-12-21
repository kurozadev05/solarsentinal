import httpx

from app.core.config import get_settings


class AIServiceError(RuntimeError):
    """The AI service gave no usable answer. status is the HTTP status to pass on."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


def check_ai() -> str:
    """Return ok, not_ready (running without a forecast model) or unavailable."""
    try:
        response = httpx.get(f"{get_settings().ai_service_url}/health/ready", timeout=2)
    except httpx.HTTPError:
        return "unavailable"
    if response.status_code == httpx.codes.OK:
        return "ok"
    if response.status_code == httpx.codes.SERVICE_UNAVAILABLE:
        return "not_ready"
    return "unavailable"


def call_ai(method: str, path: str, body: dict | None = None) -> dict:
    """Return the AI service's own answer, or raise. There is no substitute value."""
    try:
        response = httpx.request(
            method, f"{get_settings().ai_service_url}{path}", json=body, timeout=15
        )
    except httpx.HTTPError as error:
        raise AIServiceError("The AI service cannot be reached.", 503) from error
    if response.is_success:
        return response.json()
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        detail = f"HTTP {response.status_code}"
    unavailable = response.status_code == httpx.codes.SERVICE_UNAVAILABLE
    raise AIServiceError(f"The AI service answered: {detail}", 503 if unavailable else 502)
