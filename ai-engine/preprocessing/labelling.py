"""Leak-free 24-hour flare targets.

    observation time          prediction time                        prediction time + 24 h
          |---- lag 12 min ----------|(========= label window =============]|

HMI vector fields are averaged over about 18 minutes centred on their timestamp, so a field
stamped t can contain light from up to 9 minutes later. The 12-minute lag puts all of that
light before the prediction time.

A target is 1 if a flare of that class or stronger, attributed to the same region, STARTS in
the window. A flare already in progress does not count, but is flagged. A target is empty
when it would be 0 but a strong enough flare without a known region started in the window:
that flare may belong to this region.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

RANKS = {"A": 0, "B": 0, "C": 1, "M": 2, "X": 3}
TARGETS = {"target_c_24h": 1, "target_m_24h": 2, "target_x_24h": 3}


@dataclass(frozen=True)
class LabelConfig:
    horizon: pd.Timedelta = pd.Timedelta(hours=24)
    availability_lag: pd.Timedelta = pd.Timedelta(minutes=12)


def _strongest_start(flares: pd.DataFrame, after: np.ndarray, until: np.ndarray) -> np.ndarray:
    """Highest rank among flares starting in (after, until], or -1, for each window."""
    flares = flares.sort_values("start_time_utc")
    starts = flares["start_time_utc"].to_numpy()
    ranks = flares["rank"].to_numpy()
    first = np.searchsorted(starts, after, side="right")
    last = np.searchsorted(starts, until, side="right")
    return np.array(
        [ranks[i:j].max() if j > i else -1 for i, j in zip(first, last, strict=True)], dtype=int
    )


def label(
    observations: pd.DataFrame,
    flares: pd.DataFrame,
    coverage: tuple[pd.Timestamp, pd.Timestamp],
    config: LabelConfig = LabelConfig(),  # noqa: B008 (immutable)
) -> tuple[pd.DataFrame, dict]:
    """Add targets. flares needs active_region, start_time_utc, end_time_utc, flare_class."""
    # Compare plain UTC datetimes at one resolution, independent of how files were parsed.
    flares = flares.assign(
        rank=flares["flare_class"].str[0].map(RANKS),
        start_time_utc=flares["start_time_utc"].dt.tz_convert(None).astype("datetime64[ns]"),
        end_time_utc=flares["end_time_utc"].dt.tz_convert(None).astype("datetime64[ns]"),
    )
    prediction = observations["observation_time_utc"] + config.availability_lag
    covered = (prediction >= coverage[0]) & (prediction + config.horizon <= coverage[1])
    discarded = {"label_window_outside_catalogue": int((~covered).sum())}
    result = observations[covered].copy()
    result.insert(2, "prediction_time_utc", prediction[covered])

    after = result["prediction_time_utc"].dt.tz_convert(None).to_numpy("datetime64[ns]")
    until = after + config.horizon.to_timedelta64()
    strongest = np.full(len(result), -1)
    in_progress = np.zeros(len(result), dtype=bool)
    by_region = dict(list(flares.dropna(subset=["active_region"]).groupby("active_region")))
    for region, rows in result.groupby("active_region").indices.items():
        own = by_region.get(region)
        if own is None:
            continue
        strongest[rows] = _strongest_start(own, after[rows], until[rows])
        strong = own[own["rank"] >= 1]
        started = strong["start_time_utc"].to_numpy()[None, :] <= after[rows, None]
        running = strong["end_time_utc"].to_numpy()[None, :] > after[rows, None]
        in_progress[rows] = (started & running).any(axis=1)
    unknown = _strongest_start(flares[flares["active_region"].isna()], after, until)

    result.insert(3, "flare_in_progress", in_progress)
    for name, rank in TARGETS.items():
        target = pd.array(strongest >= rank, dtype="Int64")
        target[(strongest < rank) & (unknown >= rank)] = pd.NA
        result[name] = target

    undecided = result[list(TARGETS)].isna().all(axis=1)
    discarded["all_targets_uncertain"] = int(undecided.sum())
    return result[~undecided].reset_index(drop=True), discarded


def source_agreement(observations: pd.DataFrame, flares: pd.DataFrame, config: LabelConfig):
    """Share of regions with a C+ flare starting within the horizon of their last observation.

    The authors chose every region because it flared then, so a low share means that region
    numbers or times do not line up between the two sources.
    """
    strong = flares[flares["flare_class"].str[0].isin(["C", "M", "X"])]
    last = observations.groupby("active_region")["observation_time_utc"].max()
    hits = 0
    for region, time in last.items():
        starts = strong.loc[strong["active_region"] == region, "start_time_utc"]
        hits += bool(((starts > time) & (starts <= time + config.horizon)).any())
    return hits / len(last) if len(last) else 0.0
