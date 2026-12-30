"""Read the historical snapshot exported by ai-engine/scripts/export_snapshot.py.

Phase 3 replaces this file with PostgreSQL; the API stays the same.
"""

import json
from functools import lru_cache
from pathlib import Path

SNAPSHOT = Path(__file__).parents[2] / "data" / "snapshot.json"


@lru_cache
def load_snapshot() -> dict:
    return json.loads(SNAPSHOT.read_text("utf-8"))
