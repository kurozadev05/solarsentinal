"""What was fetched, when, and what failed. These endpoints never contact a provider."""

from datetime import datetime

from fastapi import APIRouter

from app.infrastructure.tables import SyncRun
from app.integrations.nasa import (
    donki_client,
    donki_service,
    helioviewer_service,
    jsoc_service,
    repository,
)

router = APIRouter()


def _describe(run: SyncRun | None) -> dict | None:
    return run and {
        "finished_at": run.finished_at,
        "start_date": run.start_date,
        "end_date": run.end_date,
        "records": run.records,
        "rejected": run.rejected,
        "error": run.error,
    }


def _dataset(session, provider: str, dataset: str) -> dict:
    success = repository.last_run(session, provider, dataset, "ok", None)
    failure = repository.last_run(session, provider, dataset, "failed", None)
    if success is None and failure is None:
        status = "never_requested"
    elif success and (failure is None or success.finished_at >= failure.finished_at):
        status = "ok"
    else:
        status = "failing"
    return {
        "provider": provider,
        "dataset": dataset,
        "status": status,
        "last_success": _describe(success),
        "last_failure": _describe(failure),
    }


@router.get("/sync-status")
def sync_status() -> dict:
    """The last success and failure of each dataset."""
    with repository.open_session() as session:
        items = [
            _dataset(session, donki_service.PROVIDER, name) for name in donki_client.CATEGORIES
        ]
        items.append(_dataset(session, helioviewer_service.PROVIDER, "images"))
        items.append(_dataset(session, jsoc_service.PROVIDER, "sharp"))
    return {"items": items, "next_cursor": None}


@router.get("/status")
def status() -> dict:
    """One line per provider."""
    with repository.open_session() as session:
        donki = [
            _dataset(session, donki_service.PROVIDER, name) for name in donki_client.CATEGORIES
        ]
        jsoc = _dataset(session, jsoc_service.PROVIDER, "sharp")
        images = _dataset(session, helioviewer_service.PROVIDER, "images")
        counts = repository.count_rows(session)

    def latest(items: list[dict]) -> datetime | None:
        return max(
            (i["last_success"]["finished_at"] for i in items if i["last_success"]), default=None
        )

    states = {i["status"] for i in donki}
    providers = [
        {
            "name": "DONKI",
            "supplies": "Space-weather events",
            "status": "failing"
            if "failing" in states
            else "ok"
            if "ok" in states
            else "never_requested",
            "last_success_at": latest(donki),
            "error": next(
                (i["last_failure"]["error"] for i in donki if i["status"] == "failing"), None
            ),
            "source": donki_service.SOURCE,
        },
        {
            "name": "Helioviewer",
            "supplies": "Solar images",
            "status": images["status"],
            "last_success_at": latest([images]),
            "error": images["last_failure"]["error"] if images["status"] == "failing" else None,
            "source": helioviewer_service.SOURCE,
        },
        {
            "name": "JSOC SHARP",
            "supplies": "Magnetic measurements of active regions",
            "status": jsoc["status"] if jsoc["last_success"] else "pending",
            "last_success_at": latest([jsoc]),
            "error": jsoc["last_failure"]["error"] if jsoc["status"] == "failing" else None,
            "source": jsoc_service.SOURCE,
        },
    ]
    return {"providers": providers, "stored_records": counts}
