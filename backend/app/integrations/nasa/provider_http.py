"""HTTP for data providers: bounded waiting, retries with backoff, and no silent surprises."""

import logging
import random
import time

import httpx

from app.integrations.nasa.nasa_config import get_nasa_settings

log = logging.getLogger("uvicorn.error")

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_WAIT_SECONDS = 30


class ProviderError(RuntimeError):
    """The provider gave no usable answer. The message is safe to show to users."""


def _wait_seconds(attempt: int, response: httpx.Response | None) -> float:
    """Follow Retry-After if given, else 1, 2, 4... seconds with some randomness."""
    if response is not None:
        try:
            return min(float(response.headers["retry-after"]), MAX_WAIT_SECONDS)
        except (KeyError, ValueError):
            pass
    return min(2**attempt * random.uniform(0.75, 1.25), MAX_WAIT_SECONDS)


def fetch(
    provider: str, url: str, params: dict | None = None, headers: dict | None = None
) -> httpx.Response:
    """GET with retries. Redirects are errors: a moved API answers with a web page instead.

    304 (not modified) is a valid answer when headers contain a condition.
    """
    settings = get_nasa_settings()
    problem = "no attempt was made"
    for attempt in range(settings.nasa_max_attempts):
        response = None
        try:
            response = httpx.get(
                url,
                params=params,
                timeout=settings.nasa_timeout_seconds,
                headers={"User-Agent": "solar-sentinel/0.1 (student research project)"}
                | (headers or {}),
            )
        except httpx.TimeoutException:
            problem = "no answer in time"
        except httpx.HTTPError as error:
            problem = f"connection failed ({type(error).__name__})"
        else:
            if response.is_success or response.status_code == httpx.codes.NOT_MODIFIED:
                return response
            if response.is_redirect:
                target = response.headers.get("location", "an unknown address")
                problem = f"the address has moved to {target}"
                break
            problem = f"HTTP {response.status_code}"
            if response.status_code not in RETRY_STATUSES:
                break
        if attempt + 1 < settings.nasa_max_attempts:
            time.sleep(_wait_seconds(attempt, response))
    log.warning("%s request failed: %s (%s)", provider, problem, url)
    raise ProviderError(f"{provider}: {problem}")


def fetch_json(provider: str, url: str, params: dict | None = None):
    """Return parsed JSON. An empty body means "no records" and is returned as None."""
    response = fetch(provider, url, params)
    if not response.content.strip():
        return None
    try:
        return response.json()
    except ValueError:
        kind = response.headers.get("content-type", "unknown type")
        log.warning("%s answered with %s instead of JSON: %s", provider, kind, url)
        raise ProviderError(f"{provider}: the answer is not JSON ({kind})") from None
