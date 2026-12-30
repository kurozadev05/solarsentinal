"""Model inputs, shared by training and prediction so that both compute them identically.

Every value for a row comes from that row or an earlier one of the same region.
"""

import pandas as pd

HED = ["energy", "shear_mean", "uj_mean", "uhc_mean", "gbh_mean", "alp_mean"]
SHARP = [
    "totusjh", "totpot", "totusjz", "absnjzh", "savncpp",
    "usflux", "area_acr", "meanpot", "r_value", "shrgt45",
]  # fmt: skip
# An explicit list: a new column in the data can never become a feature by accident.
FEATURES = [f"hed_{name}" for name in HED] + [f"sharp_{name}" for name in SHARP]
MAX_CARRY = pd.Timedelta(minutes=37)


def build_features(observations: pd.DataFrame) -> pd.DataFrame:
    """Return FEATURES, filling a gap with the region's previous value if at most 37 min old.

    The HED and SHARP tables sample some regions 12 to 24 minutes apart, so a row often has
    only half of its values. Anything still missing is imputed inside the model.
    """
    ordered = observations.sort_values(["active_region", "observation_time_utc"])
    groups = ordered.groupby("active_region")
    recent = groups["observation_time_utc"].diff() <= MAX_CARRY
    previous = groups[FEATURES].shift(1).where(recent)
    return ordered[FEATURES].fillna(previous).loc[observations.index]
