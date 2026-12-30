"""Schema-driven checks shared by dataset_inspector and preprocessing. Never modifies data.

A finding is {check, severity, message, count}. Severity "error" means the file cannot be
trusted as documented; "warning" means usable, but preprocessing must handle it.
"""

import pandas as pd

FLARE_CLASS = r"^([ABCMX])(\d+(?:\.\d+)?)$"
CLASS_BASE = {"A": 1e-8, "B": 1e-7, "C": 1e-6, "M": 1e-5, "X": 1e-4}


def finding(check: str, severity: str, message: str, count: int = 0) -> dict:
    return {"check": check, "severity": severity, "message": message, "count": int(count)}


def check_columns(frame: pd.DataFrame, schema: dict) -> list[dict]:
    expected = schema["columns"]
    results = []
    if missing := [c for c in expected if c not in frame]:
        results.append(finding("columns", "error", f"missing columns: {missing}", len(missing)))
    if extra := [c for c in frame if c not in expected]:
        results.append(finding("columns", "error", f"unexpected columns: {extra}", len(extra)))
    return results


def check_values(frame: pd.DataFrame, schema: dict) -> list[dict]:
    """Missing values, non-numeric text, and values outside the physically plausible range.

    The ranges are wide. Their job is to expose a wrong unit (a factor of 1e2 or more) or a
    sentinel value such as -9999, not to filter outliers.
    """
    results = []
    for name, spec in schema["columns"].items():
        column = frame[name]
        if missing := column.isna().sum():
            severity = "info" if spec.get("nullable") else "warning"
            results.append(finding("missing", severity, f"{name}: missing values", missing))
        if "allowed" in spec and (bad := (~column.dropna().isin(spec["allowed"])).sum()):
            results.append(finding("values", "error", f"{name}: undocumented categories", bad))
        if "range" in spec:
            numeric = pd.to_numeric(column, errors="coerce")
            if text := (numeric.isna() & column.notna()).sum():
                results.append(finding("values", "error", f"{name}: not a number", text))
            low, high = spec["range"]
            if outside := (numeric.notna() & ~numeric.between(low, high)).sum():
                message = f"{name}: outside plausible range [{low:g}, {high:g}], check the unit"
                results.append(finding("units", "warning", message, outside))
    return results


def parse_times(column: pd.Series, spec: dict) -> pd.Series:
    """Parse with the exact documented format; anything else becomes NaT."""
    return pd.to_datetime(column.astype("string"), format=spec["time_format"], errors="coerce")


def check_times(frame: pd.DataFrame, schema: dict) -> list[dict]:
    results = []
    low, high = (pd.Timestamp(t) for t in schema["time_range"])
    for name, spec in schema["columns"].items():
        if "time_format" not in spec:
            continue
        times = parse_times(frame[name], spec)
        if invalid := (times.isna() & frame[name].notna()).sum():
            results.append(finding("timestamps", "error", f"{name}: invalid format", invalid))
        if outside := (times.notna() & ~times.between(low, high)).sum():
            message = f"{name}: outside {low.date()} to {high.date()}"
            results.append(finding("timestamps", "error", message, outside))
    return results


def check_duplicates(frame: pd.DataFrame, schema: dict) -> list[dict]:
    key = schema["key"]
    exact = frame.duplicated()
    conflicting = frame[~exact].duplicated(key)
    results = []
    if exact.any():
        results.append(finding("duplicates", "warning", "identical repeated rows", exact.sum()))
    if conflicting.any():
        message = f"same {key} with different values"
        results.append(finding("duplicates", "error", message, conflicting.sum()))
    return results


def check_flare_physics(frame: pd.DataFrame) -> list[dict]:
    """Flare class must agree with irradiance, and start <= peak <= end."""
    results = []
    parts = frame["flare_class"].astype("string").str.extract(FLARE_CLASS)
    if bad := parts[0].isna().sum():
        results.append(finding("labels", "error", "flare_class: missing or unreadable", bad))
    base = parts[0].map(CLASS_BASE).astype(float)
    magnitude = pd.to_numeric(frame["xrsb_irrad"], errors="coerce") / base
    # A class is printed with one decimal, so allow for rounding or truncation.
    mismatch = (magnitude - parts[1].astype(float)).abs() > 0.101
    if mismatch.any():
        message = "flare_class disagrees with xrsb_irrad (wrong unit or old scaling factor?)"
        results.append(finding("labels", "error", message, mismatch.sum()))
    start, peak, end = (
        pd.to_datetime(frame[c], errors="coerce") for c in ("start_time", "time", "end_time")
    )
    if late_start := (start > peak).sum():  # labels depend on the start time
        results.append(finding("timestamps", "error", "flare starts after its peak", late_start))
    if early_end := (peak > end).sum():
        results.append(finding("timestamps", "warning", "flare ends before its peak", early_end))
    return results


def validate_table(frame: pd.DataFrame, schema: dict) -> list[dict]:
    results = check_columns(frame, schema)
    if results:  # every other check relies on the documented columns
        return results
    results += check_values(frame, schema) + check_times(frame, schema)
    results += check_duplicates(frame, schema)
    if schema.get("flare_catalogue"):
        results += check_flare_physics(frame)
    return results


def has_errors(findings: list[dict]) -> bool:
    return any(f["severity"] == "error" for f in findings)
