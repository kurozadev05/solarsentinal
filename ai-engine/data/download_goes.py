"""Collect the NOAA/NCEI science-quality GOES XRS Flare Report (GOES-8 to GOES-19, 1995 on).

The mission-length CSV is reissued as new flares are added, and its name carries the coverage
dates. Each release goes into its own folder, so earlier downloads stay untouched.
"""

import re

import httpx

from data.common import Collector, DownloadError, http_client, run_cli

BASE_URL = (
    "https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/"
    "goes/multi/l2/data/xrsf-l2-flrpt_science/csv/"
)
METADATA_FILE = "sci_xrsf-l2-flrpt_geo_metadata.json"
MISSION_FILE = re.compile(
    r"sci_xrsf-l2-flrpt_geo_(?P<release>s\d{8}_e(?P<end>\d{8})_v(?P<version>\d+-\d+-\d+))\.csv"
)


def latest_release(listing: str) -> re.Match:
    """Pick the newest mission-length file: highest version, then latest coverage end."""
    matches = list(MISSION_FILE.finditer(listing))
    if not matches:
        raise DownloadError("no mission-length flare report in the directory listing")
    return max(matches, key=lambda m: ([int(n) for n in m["version"].split("-")], m["end"]))


def collect(collector: Collector, base_url: str = BASE_URL) -> None:
    try:
        response = collector.client.get(base_url)
        response.raise_for_status()
        release = latest_release(response.text)
    except (httpx.HTTPError, DownloadError) as error:
        collector.record_failure(base_url, error)
        raise DownloadError(f"{base_url}: {error}") from error
    # NCEI publishes no checksums here; size is verified and SHA-256 is recorded.
    for filename in (release[0], METADATA_FILE):
        collector.fetch(base_url + filename, f"{release['release']}/{filename}")


def main() -> None:
    with http_client() as client:
        collect(Collector("goes", client))


if __name__ == "__main__":
    run_cli(main)
