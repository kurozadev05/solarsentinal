"""Clean observations. Rows are dropped only for a counted reason; nothing is imputed.

Scaling (z-scores) is deliberately absent: its statistics must be fitted on training folds
only, so it belongs to model training.
"""

import pandas as pd
from astropy import units as u
from astropy.time import Time

from data.validation import parse_times

# NOAA region numbers passed 10000 in mid-2002. SWPC products may drop the leading digit.
FIVE_DIGIT_REGIONS_SINCE = pd.Timestamp("2002-07-01", tz="UTC")


def to_utc(times: pd.Series, scale: str) -> pd.Series:
    """Convert naive timestamps in the given scale ("tai" or "utc") to UTC."""
    if scale == "utc" or times.empty:
        return times.dt.tz_localize("UTC")
    utc = Time(times.to_numpy(dtype="datetime64[ns]"), scale=scale).utc.to_datetime()
    return pd.Series(pd.DatetimeIndex(utc), index=times.index).dt.tz_localize("UTC").dt.round("s")


def normalize_regions(numbers: pd.Series, times: pd.Series) -> pd.Series:
    """Restore the fifth digit of NOAA region numbers, for example 2192 to 12192."""
    numbers = pd.to_numeric(numbers, errors="coerce").astype("Int64")
    short = (numbers < 10000) & (times >= FIVE_DIGIT_REGIONS_SINCE)
    return numbers.where(~short.fillna(False), numbers + 10000)


def normalize_units(frame: pd.DataFrame, source: dict, target: dict) -> dict[str, str]:
    """Convert columns in place where both units are known and differ. Return what was done."""
    actions = {}
    for name, wanted in target.items():
        found = source.get(name)
        if found is None:
            actions[name] = "unit not documented: left unchanged"
        elif found == wanted:
            actions[name] = f"already in {wanted}"
        else:
            frame[name] = frame[name] * u.Unit(found).to(u.Unit(wanted))
            actions[name] = f"converted from {found} to {wanted}"
    return actions


def clean_table(raw: pd.DataFrame, schema: dict, scale: str) -> tuple[pd.DataFrame, dict]:
    """Return clean rows keyed by (active_region, observation_time_utc), and discard counts."""
    region, time = schema["key"]
    frame = raw.copy()
    discarded = {}

    def drop(reason: str, bad: pd.Series) -> None:
        nonlocal frame
        discarded[reason] = int(bad.sum())
        frame = frame[~bad]

    drop("exact_duplicate", frame.duplicated())
    # Nothing tells us which conflicting row is right, so none of them is kept.
    drop("conflicting_duplicate", frame.duplicated([region, time], keep=False))

    times = parse_times(frame[time], schema["columns"][time])
    low, high = (pd.Timestamp(t) for t in schema["time_range"])
    drop("invalid_timestamp", ~times.between(low, high))
    drop("missing_active_region", frame[region].isna())

    outside = pd.Series(False, index=frame.index)
    features = [name for name, spec in schema["columns"].items() if spec["type"] == "float"]
    for name in features:
        low, high = schema["columns"][name]["range"]
        outside |= frame[name].notna() & ~frame[name].between(low, high)
    drop("implausible_value", outside)
    drop("no_feature_values", frame[features].isna().all(axis=1))

    observed = to_utc(parse_times(frame[time], schema["columns"][time]), scale)
    frame = frame.drop(columns=[region, time])
    frame.insert(0, "active_region", normalize_regions(raw.loc[frame.index, region], observed))
    frame.insert(1, "observation_time_utc", observed)
    return frame.reset_index(drop=True), discarded


def merge_tables(hed: pd.DataFrame, sharp: pd.DataFrame) -> pd.DataFrame:
    """Join both tables and keep rows found in only one, with has_hed / has_sharp flags."""
    key = ["active_region", "observation_time_utc"]
    hed = hed.rename(columns={c: f"hed_{c.lower()}" for c in hed if c not in key})
    sharp = sharp.rename(columns={c: f"sharp_{c.lower()}" for c in sharp if c not in key})
    merged = hed.merge(sharp, on=key, how="outer", indicator=True, validate="one_to_one")
    side = merged.pop("_merge")
    merged.insert(2, "has_hed", side.isin(["both", "left_only"]))
    merged.insert(3, "has_sharp", side.isin(["both", "right_only"]))
    # The authors' class describes the flare that follows: a label, never a feature.
    source_class = merged.pop("hed_level").combine_first(merged.pop("sharp_level"))
    merged.insert(4, "source_flare_class", source_class)
    merged = merged.sort_values(key, ignore_index=True)
    previous = merged.groupby("active_region")["observation_time_utc"].diff()
    merged.insert(5, "minutes_since_previous", previous.dt.total_seconds() / 60)
    return merged
