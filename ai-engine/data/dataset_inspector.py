"""Inspect and validate every collected file. Read-only: originals are never changed.

    python -m data.dataset_inspector

Writes metadata/validation_report.json. Exits with 1 if any file has an error.
"""

import json
import sys
import tarfile
import zlib
from pathlib import Path

import pandas as pd

from data.common import (
    METADATA_DIR,
    RAW_DIR,
    file_digest,
    logged_sha256,
    read_json,
    utc_now,
    write_json,
)
from data.validation import finding, has_errors, validate_table

ARCHIVE_SAMPLE = 50  # time-series files opened per archive


def find_schema(schemas: dict, relative: str) -> dict | None:
    """Return the schema whose glob matches the path below raw/."""
    return next((s for s in schemas.values() if Path(relative).match(s["files"])), None)


def inspect_table(path: Path, schema: dict) -> dict:
    try:
        frame = pd.read_csv(path)
    except (ValueError, OSError) as error:  # ParserError and UnicodeDecodeError included
        return {"findings": [finding("corrupted", "error", f"cannot be parsed: {error}")]}
    report = {
        "records": len(frame),
        "columns": list(frame.columns),
        "findings": validate_table(frame, schema),
    }
    for name in schema.get("summarize", []):
        if name in frame:
            report[f"{name}_counts"] = {
                str(k): int(v) for k, v in frame[name].value_counts().items()
            }
    return report


def inspect_archive(path: Path) -> dict:
    """Read a .tar.gz to the end, which verifies it, and sample the tables inside."""
    members, headers, sampled_rows, sampled_missing = 0, {}, 0, 0
    try:
        with tarfile.open(path, "r:*") as archive:
            for member in archive:
                if not member.isfile() or not member.name.endswith(".csv"):
                    continue
                members += 1
                if members <= ARCHIVE_SAMPLE:
                    frame = pd.read_csv(archive.extractfile(member), sep=None, engine="python")
                    header = ",".join(map(str, frame.columns))
                    headers[header] = headers.get(header, 0) + 1
                    sampled_rows += len(frame)
                    sampled_missing += int(frame.isna().sum().sum())
    except (tarfile.TarError, EOFError, OSError, zlib.error, ValueError) as error:
        return {"findings": [finding("corrupted", "error", f"cannot be read: {error}")]}
    message = "column names are reported as found; compare them before use"
    findings = [finding("columns", "warning", message)]
    if len(headers) > 1:
        findings.append(finding("columns", "error", "files have different columns", len(headers)))
    if sampled_missing:
        findings.append(finding("missing", "info", "missing values in sample", sampled_missing))
    return {
        "time_series_files": members,
        "sampled_files": min(members, ARCHIVE_SAMPLE),
        "sampled_rows": sampled_rows,
        "columns": [header.split(",") for header in headers],
        "findings": findings,
    }


def inspect_file(path: Path, relative: str, schemas: dict, checksums: dict) -> dict:
    report = {"file": relative, "bytes": path.stat().st_size, "findings": []}
    if relative not in checksums:
        report["findings"].append(finding("integrity", "error", "not in download_log.json"))
    elif file_digest(path) != checksums[relative]:
        report["findings"].append(finding("integrity", "error", "changed since download"))
    schema = find_schema(schemas, relative)
    if schema:
        details = inspect_table(path, schema)
    elif relative.endswith((".tar.gz", ".tgz", ".tar")):
        details = inspect_archive(path)
    elif relative.endswith((".csv", ".tab", ".nc")):
        details = {"findings": [finding("columns", "warning", "no schema: not validated")]}
    else:
        details = {"findings": []}  # README, license, metadata: integrity check only
    findings = report["findings"] + details.pop("findings")
    return {**report, **details, "findings": findings}


def compare_sharp_and_hed(raw_dir: Path) -> list[dict]:
    """The authors state both tables cover identical active regions. Check that."""
    paths = [raw_dir / "hed" / f"{name} parameters.csv" for name in ("HED", "SHARP")]
    if not all(p.exists() for p in paths):
        return []
    hed, sharp = (pd.read_csv(p) for p in paths)
    results = []
    only_hed = sorted(set(hed["AR"]) - set(sharp["AR"]))
    only_sharp = sorted(set(sharp["AR"]) - set(hed["AR"]))
    if only_hed or only_sharp:
        message = f"regions differ. Only HED: {only_hed}. Only SHARP: {only_sharp}"
        results.append(finding("consistency", "warning", message, len(only_hed) + len(only_sharp)))
    merged = hed.drop_duplicates(["AR", "time"]).merge(
        sharp.drop_duplicates(["AR", "time"]), on=["AR", "time"]
    )
    message = "unique (region, time) pairs present in both tables"
    results.append(finding("consistency", "info", message, len(merged)))
    if labels := (merged["level"] != merged["Level"]).sum():
        results.append(finding("labels", "error", "HED and SHARP labels disagree", labels))
    if excess := (merged["energy"] > merged["TOTPOT"]).sum():
        message = "HED free energy exceeds that of the whole region (TOTPOT)"
        results.append(finding("units", "warning", message, excess))
    return results


def inspect_all(raw_dir: Path = RAW_DIR, metadata_dir: Path = METADATA_DIR) -> dict:
    schemas = read_json(metadata_dir / "dataset_schema.json")["tables"]
    log_path = metadata_dir / "download_log.json"
    checksums = logged_sha256(read_json(log_path)) if log_path.exists() else {}
    files = []
    for path in sorted(p for p in raw_dir.rglob("*") if p.is_file() and p.name != ".gitkeep"):
        relative = path.relative_to(raw_dir).as_posix()
        files.append(inspect_file(path, relative, schemas, checksums))
    present = {file["file"] for file in files}
    lost = [
        finding("integrity", "error", f"missing file: {f}") for f in checksums if f not in present
    ]
    collected = {file["file"].split("/")[0] for file in files}
    return {
        "generated_at": utc_now(),
        "datasets": {
            name: "collected" if name in collected else "not collected"
            for name in read_json(metadata_dir / "dataset_sources.json")["datasets"]
        },
        "files": files,
        "cross_checks": compare_sharp_and_hed(raw_dir) + lost,
    }


def main() -> None:
    report = inspect_all()
    write_json(METADATA_DIR / "validation_report.json", report)
    findings = [f for file in report["files"] for f in file["findings"]] + report["cross_checks"]
    print(json.dumps(report["datasets"]))
    for file in report["files"]:
        print(f"\n{file['file']}: {file.get('records', '-')} records")
        for f in file["findings"]:
            print(f"  {f['severity']:8}{f['check']:12}{f['count']:>7}  {f['message']}")
    print("\ncross checks")
    for f in report["cross_checks"]:
        print(f"  {f['severity']:8}{f['check']:12}{f['count']:>7}  {f['message']}")
    sys.exit(has_errors(findings))


if __name__ == "__main__":
    main()
