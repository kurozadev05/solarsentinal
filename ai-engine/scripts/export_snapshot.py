"""Export one historical moment for the backend. Run from ai-engine/:

    python -m scripts.export_snapshot

Joins checked positions and events with each region's last observation at or before the
snapshot time. A region without observations is exported without measurements.
"""

import pandas as pd

from data.common import DATA_DIR, METADATA_DIR, read_json, write_json
from solar_ai.features import FEATURES, build_features

EVENTS = METADATA_DIR / "events_2021-10-28.json"
OUTPUT = DATA_DIR.parents[1] / "backend" / "data" / "snapshot.json"


def main() -> None:
    events = read_json(EVENTS)
    snapshot = pd.Timestamp(events["snapshot_time"])
    rows = pd.read_csv(
        DATA_DIR / "processed" / "cleaned_observations.csv", parse_dates=["observation_time_utc"]
    )
    rows[FEATURES] = build_features(rows)
    sources = events["sources"]
    regions = []
    for region in events["regions"]:
        own = rows[
            (rows["active_region"] == region["active_region"])
            & (rows["observation_time_utc"] <= snapshot)
        ].sort_values("observation_time_utc")
        observation = None
        if len(own):
            last = own.iloc[-1]
            observation = {
                "observed_at": last["observation_time_utc"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "measurements": {
                    name: None if pd.isna(last[name]) else float(last[name]) for name in FEATURES
                },
                "source": {
                    "title": "SDO/HMI, SHARP and HED parameters (Li et al. 2024)",
                    "url": "https://doi.org/10.5281/zenodo.13734431",
                },
            }
        regions.append(
            {
                "active_region": region["active_region"],
                "position": {
                    "latitude_deg": region["latitude_deg"],
                    "longitude_deg": region["longitude_deg"],
                    "valid_at": events["snapshot_time"],
                    "source": sources[region["source"]],
                },
                "observation": observation,
            }
        )
    flares = []
    for flare in events["flares"]:
        cme = flare.get("cme")
        flares.append(
            flare
            | {
                "id": f"{flare['active_region']}-{flare['peak'][:16]}",
                "source": sources[flare["source"]],
                "cme": cme and cme | {"source": sources[cme["source"]]},
            }
        )
    write_json(
        OUTPUT,
        {"snapshot_time": events["snapshot_time"], "regions": regions, "flares": flares},
    )
    print(f"written: {OUTPUT}")


if __name__ == "__main__":
    main()
