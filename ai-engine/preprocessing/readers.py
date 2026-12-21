"""Read raw files without changing them. Every table is verified before it is returned."""

from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from data.common import file_digest, logged_sha256
from data.validation import finding, has_errors, validate_table
from preprocessing import VerificationError

GOES_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def verify(frame: pd.DataFrame, schema: dict, name: str) -> list[dict]:
    findings = validate_table(frame, schema)
    if has_errors(findings):
        problems = "; ".join(f["message"] for f in findings if f["severity"] == "error")
        raise VerificationError(f"{name}: {problems}")
    return findings


def verify_integrity(path: Path, raw_dir: Path, log_entries: list[dict]) -> str:
    """Return the SHA-256 if the file is exactly what was downloaded."""
    relative = path.relative_to(raw_dir).as_posix()
    digest = file_digest(path)
    if logged_sha256(log_entries).get(relative) != digest:
        raise VerificationError(f"{relative}: checksum does not match download_log.json")
    return digest


def read_magnetic(raw_dir: Path, schema: dict) -> tuple[Path, pd.DataFrame, list[dict]]:
    path = raw_dir / schema["files"]
    if not path.exists():
        raise VerificationError(f"{schema['files']} not found: run python -m data.download_hed")
    frame = pd.read_csv(path)
    return path, frame, verify(frame, schema, path.name)


def read_goes_netcdf(path: Path, schema: dict) -> pd.DataFrame:
    """Load the NetCDF edition into the same columns as the CSV edition."""
    # In NetCDF, a location is one variable with two values per flare. NCEI's metadata JSON
    # gives the order as (lon, lat) and (x, y).
    pairs = {
        "flare_loc_swpc_hgs": ("lon", "lat"),
        "flare_loc_xrs_hgs": ("lon", "lat"),
        "flare_loc_xrs_hpc": ("x", "y"),
    }
    columns = {}
    with xr.open_dataset(path, engine="h5netcdf") as dataset:
        for name, variable in dataset.variables.items():
            values = variable.values
            if name in pairs:
                for index, suffix in enumerate(pairs[name]):
                    columns[f"{name}_{suffix}"] = values[:, index]
            elif np.issubdtype(values.dtype, np.datetime64):
                columns[name] = pd.Series(values).dt.strftime(GOES_TIME_FORMAT)
            elif values.dtype.kind in "SO":
                text = [v.decode() if isinstance(v, bytes) else v for v in values]
                columns[name] = pd.Series(text, dtype="object").replace("", None)
            else:
                columns[name] = values
    # Extra variables are kept, so that verification reports them.
    order = [c for c in schema["columns"] if c in columns]
    return pd.DataFrame(columns)[order + [c for c in columns if c not in order]]


def read_goes(raw_dir: Path, schema: dict):
    """Return (path, frame, findings, coverage) for the newest collected release."""
    candidates = [
        p
        for suffix in (".csv", ".nc")
        for p in raw_dir.glob(schema["files"].removesuffix(".csv") + suffix)
    ]
    if not candidates:
        raise VerificationError(
            "GOES flare catalogue not found, so labels cannot be built. "
            "Run python -m data.download_goes on a machine that can reach data.ngdc.noaa.gov"
        )
    # Release folders are named s<start>_e<end>_v<version>. Newest end first, CSV preferred.
    path = max(candidates, key=lambda p: (p.parent.name.split("_")[1], p.suffix == ".csv"))
    start, end = (part[1:] for part in path.parent.name.split("_")[:2])
    # The end date is used as 00:00 because the last day may be incomplete.
    coverage = (pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC"))
    frame = pd.read_csv(path) if path.suffix == ".csv" else read_goes_netcdf(path, schema)
    findings = verify(frame, schema, path.name)
    if frame.empty:
        raise VerificationError(f"{path.name}: no flares")
    unattributed = frame["active_region"].isna().sum()
    message = "flares without an active region (they make some negative labels uncertain)"
    findings.append(finding("regions", "warning", message, unattributed))
    return path, frame, findings, coverage
