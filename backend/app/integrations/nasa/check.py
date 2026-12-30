"""Ask each provider (NOAA, NASA, Helioviewer, JSOC) one real question and show the answer:

    python -m app.integrations.nasa.check

Uses no database and stores nothing. Exit code 1 if any provider except JSOC fails.
"""

import sys
from datetime import UTC, date, datetime, timedelta

from app.integrations.nasa import donki_client, helioviewer_service, jsoc_service
from app.integrations.nasa.donki_parser import parse_record
from app.integrations.nasa.nasa_config import get_nasa_settings
from app.integrations.nasa.provider_http import fetch, fetch_json
from app.integrations.noaa.datasets import DATASETS, NoaaSettings

EVENT_DAY = date(2021, 10, 28)


def check_noaa(name: str) -> str:
    dataset = DATASETS[name]
    rows = dataset.parse(fetch("NOAA SWPC", NoaaSettings().swpc_base_url + dataset.path).content)
    observed = [row for row in rows if row.get("kind") != "predicted"]
    newest = {k: v for k, v in observed[-1].items() if k != "message"}
    return f"{len(rows)} rows, newest: {newest}"


def check_donki(category: str) -> str:
    records = donki_client.get_records(category, EVENT_DAY, EVENT_DAY + timedelta(days=7))
    events = [parse_record(category, record) for record in records]
    if not events:
        return "answered, no records in these days"
    return f"{len(events)} records, first: {events[0].source_event_id}"


def check_image() -> str:
    base = get_nasa_settings().helioviewer_base_url
    key = "aia-193"
    body = fetch_json(
        "Helioviewer",
        f"{base}/getClosestImage/",
        {
            "date": "2021-10-28T15:35:00Z",
            "sourceId": helioviewer_service.INSTRUMENTS[key]["source_id"],
        },
    )
    image = helioviewer_service._parse(key, body)
    file = fetch(
        "Helioviewer",
        f"{base}/downloadImage/",
        {"id": image.source_image_id, "width": 512, "type": "jpg"},
    )
    if not file.content.startswith(b"\xff\xd8\xff"):
        raise RuntimeError("the file is not a JPEG")
    return f"image {image.source_image_id} from {image.observed_at}, {len(file.content)} bytes"


def check_jsoc() -> str:
    settings = get_nasa_settings()
    start = datetime.now(UTC) - timedelta(hours=12)
    body = fetch_json(
        "JSOC",
        f"{settings.jsoc_base_url}/jsoc_info",
        {
            "op": "rs_list",
            "ds": f"{settings.jsoc_sharp_series}[][{start:%Y.%m.%d_%H:%M:%S}_TAI/12h]",
            "key": ",".join(jsoc_service.KEYWORDS),
        },
    )
    rows = jsoc_service.parse_records(body, settings.jsoc_sharp_series)
    if not rows:
        return "answered, no records in the last 12 hours"
    row = max(rows, key=lambda r: r.observed_at)
    return f"{len(rows)} records, newest {row.observed_at}, example: {row.measurements}"


def main() -> None:
    checks = [(f"NOAA {name}", True, lambda n=name: check_noaa(n)) for name in DATASETS]
    checks += [
        (f"DONKI {name}", True, lambda n=name: check_donki(n)) for name in donki_client.CATEGORIES
    ]
    checks += [
        ("Helioviewer image", True, check_image),
        ("JSOC SHARP (pending)", False, check_jsoc),
    ]
    failed = False
    for name, required, check in checks:
        try:
            print(f"OK      {name}: {check()}")
        except Exception as error:  # report every provider, whatever goes wrong
            failed |= required
            print(f"FAILED  {name}: {error}")
    sys.exit(failed)


if __name__ == "__main__":
    main()
