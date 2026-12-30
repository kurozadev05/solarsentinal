import json
from pathlib import Path

import httpx
import pytest

from app.core.config import get_settings
from app.infrastructure.database import get_engine
from app.infrastructure.tables import Base
from app.integrations.nasa import provider_http
from app.integrations.nasa.nasa_config import get_nasa_settings
from app.services.live_data_manager import get_live_data

FIXTURES = Path(__file__).parent / "fixtures"
JPEG = b"\xff\xd8\xff\xe0 test image"


@pytest.fixture
def nasa(monkeypatch, tmp_path):
    """An empty database and fake providers that answer from the fixture files.

    nasa["answers"][name] replaces an answer: a response, an exception, or a list used in turn.
    """
    for function in (get_settings, get_nasa_settings, get_engine, get_live_data):
        function.cache_clear()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("IMAGE_CACHE_DIR", str(tmp_path / "images"))
    Base.metadata.create_all(get_engine())
    state = {"answers": {}, "calls": [], "waits": [], "headers": {}}

    def get(url, params=None, headers=None, **_):
        name = url.rstrip("/").rsplit("/", 1)[1]
        state["calls"].append((name, dict(params or {})))
        state["headers"][name] = headers or {}
        answer = state["answers"].get(name)
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if isinstance(answer, Exception):
            raise answer
        if answer is not None:
            return answer
        if name == "downloadImage":
            return httpx.Response(200, content=JPEG)
        if name == "jsoc_info":
            raise httpx.ConnectError("no fixture")
        if name.endswith(".json"):
            return httpx.Response(200, content=(FIXTURES / "noaa" / name).read_bytes())
        records = json.loads((FIXTURES / "nasa" / f"{name}.json").read_text())
        return httpx.Response(200, json=records)

    monkeypatch.setattr(provider_http.httpx, "get", get)
    monkeypatch.setattr(provider_http.time, "sleep", state["waits"].append)
    yield state
    get_engine().dispose()
    for function in (get_settings, get_nasa_settings, get_engine, get_live_data):
        function.cache_clear()
