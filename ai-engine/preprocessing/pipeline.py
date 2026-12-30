"""Run the preprocessing pipeline: python -m preprocessing.pipeline

Exit code 0: all outputs written. Exit code 2: stopped because something could not be
verified; both reports say why, and no labelled dataset is left behind.
"""

import logging
import sys
from pathlib import Path

import pandas as pd

from data.common import DATA_DIR, METADATA_DIR, RAW_DIR, read_json, utc_now, write_json
from preprocessing import VerificationError
from preprocessing.cleaning import (
    clean_table,
    merge_tables,
    normalize_regions,
    normalize_units,
)
from preprocessing.labelling import TARGETS, LabelConfig, label, source_agreement
from preprocessing.readers import read_goes, read_magnetic, verify_integrity

PROCESSED_DIR = DATA_DIR / "processed"
MINIMUM_AGREEMENT = 0.5
# The HED/SHARP files do not state their time standard. Their 12-minute grid is that of the
# SHARP keyword T_REC, which is in TAI. If they were UTC, times would be 34 to 37 s early.
MAGNETIC_TIME_SCALE = "tai"
CANONICAL_UNITS = {
    "TOTUSJH": "G2 m-1",
    "TOTPOT": "erg cm-1",
    "TOTUSJZ": "A",
    "ABSNJZH": "G2 m-1",
    "SAVNCPP": "A",
    "USFLUX": "Mx",
    "AREA_ACR": "microhemisphere",
    "MEANPOT": "erg cm-3",
    "R_VALUE": "log10(Mx)",
    "SHRGT45": "percent",
}

log = logging.getLogger("preprocessing")


def prepare_flares(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Keep every distinct flare. Overlapping flares stay separate, each with its own start."""
    unique = raw.drop_duplicates()
    start = pd.to_datetime(unique["start_time"], utc=True)
    region = normalize_regions(unique["active_region"], start)
    flares = pd.DataFrame(
        {
            "active_region": region,
            "start_time_utc": start,
            "end_time_utc": pd.to_datetime(unique["end_time"], utc=True),
            "flare_class": unique["flare_class"],
        }
    )
    changed = (region != pd.to_numeric(unique["active_region"], errors="coerce")).fillna(False)
    return flares, {
        "rows": len(raw),
        "exact_duplicates_removed": len(raw) - len(unique),
        "region_numbers_restored_to_five_digits": int(changed.sum()),
        "without_region_by_class": flares.loc[flares["active_region"].isna(), "flare_class"]
        .str[0]
        .value_counts()
        .to_dict(),
    }


def missing_analysis(observations: pd.DataFrame) -> dict:
    gaps = observations["minutes_since_previous"].dropna().round()
    return {
        "missing_values": {c: int(n) for c, n in observations.isna().sum().items() if n},
        "rows_in_both_tables": int((observations["has_hed"] & observations["has_sharp"]).sum()),
        "rows_only_in_hed": int((~observations["has_sharp"]).sum()),
        "rows_only_in_sharp": int((~observations["has_hed"]).sum()),
        "minutes_between_observations": {
            str(int(k)): int(v) for k, v in gaps.value_counts().sort_index().items()
        },
        "policy": "Gaps are reported and kept. No value is interpolated or imputed.",
    }


def target_summary(labelled: pd.DataFrame) -> tuple[dict, list[str]]:
    summary, warnings = {}, []
    for name in TARGETS:
        column = labelled[name]
        positive, negative = int((column == 1).sum()), int((column == 0).sum())
        summary[name] = {
            "positive": positive,
            "negative": negative,
            "uncertain": int(column.isna().sum()),
            "regions_with_positive": int(
                labelled.loc[(column == 1).fillna(False), "active_region"].nunique()
            ),
        }
        if min(positive, negative) == 0:
            warnings.append(f"{name} has only one class: a model cannot be trained on it")
        elif min(positive, negative) < 0.05 * (positive + negative):
            warnings.append(f"{name} is severely imbalanced ({positive} to {negative})")
    return summary, warnings


def run(
    raw_dir: Path = RAW_DIR,
    metadata_dir: Path = METADATA_DIR,
    output_dir: Path = PROCESSED_DIR,
    config: LabelConfig | None = None,
) -> dict:
    config = config or LabelConfig()
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in ("cleaned_observations.csv", "labelled_dataset.csv"):
        (output_dir / name).unlink(missing_ok=True)  # never leave results of an earlier run

    quality = {"generated_at": utc_now(), "status": "complete", "inputs": {}}
    report = {
        "generated_at": utc_now(),
        "status": "complete",
        "configuration": {
            "prediction_horizon_hours": config.horizon.total_seconds() / 3600,
            "availability_lag_minutes": config.availability_lag.total_seconds() / 60,
            "label_window": "flare start in (prediction time, prediction time + horizon]",
            "magnetic_time_scale": f"{MAGNETIC_TIME_SCALE} (assumed: not documented by source)",
        },
        "rows": {},
        "outputs": [],
        "warnings": [
            "The HED/SHARP release holds only the 24 hours before a chosen C, M or X flare. "
            "It has no quiet regions, so scores from it do not describe operational skill.",
            "Split by active_region and by time, never by row: rows of a region overlap.",
        ],
    }
    try:
        _process(raw_dir, metadata_dir, output_dir, config, quality, report)
    except VerificationError as error:
        for content in (quality, report):
            content["status"] = "blocked"
            content["reason"] = str(error)
    write_json(output_dir / "data_quality_report.json", quality)
    write_json(output_dir / "preprocessing_report.json", report)
    return report


def _process(raw_dir, metadata_dir, output_dir, config, quality, report) -> None:
    schemas = read_json(metadata_dir / "dataset_schema.json")["tables"]
    log_path = metadata_dir / "download_log.json"
    entries = read_json(log_path) if log_path.exists() else []

    tables = {}
    for name in ("hed", "sharp_hed"):
        path, raw, findings = read_magnetic(raw_dir, schemas[name])
        digest = verify_integrity(path, raw_dir, entries)
        cleaned, discarded = clean_table(raw, schemas[name], MAGNETIC_TIME_SCALE)
        quality["inputs"][name] = {"file": path.name, "sha256": digest, "findings": findings}
        report["rows"][name] = {"input": len(raw), "discarded": discarded, "kept": len(cleaned)}
        tables[name] = cleaned
    units = {c: s.get("unit") for c, s in schemas["sharp_hed"]["columns"].items()}
    report["units"] = normalize_units(tables["sharp_hed"], units, CANONICAL_UNITS)
    report["units"]["HED columns"] = "units not documented: left unchanged"

    observations = merge_tables(tables["hed"], tables["sharp_hed"])
    quality["observations"] = missing_analysis(observations)
    report["rows"]["cleaned_observations"] = len(observations)
    report["active_regions"] = int(observations["active_region"].nunique())
    _write_csv(observations, output_dir / "cleaned_observations.csv", report)

    path, raw_flares, findings, coverage = read_goes(raw_dir, schemas["goes_flare_report"])
    digest = verify_integrity(path, raw_dir, entries)
    quality["inputs"]["goes"] = {"file": path.name, "sha256": digest, "findings": findings}
    flares, report["flares"] = prepare_flares(raw_flares)
    agreement = source_agreement(observations, flares, config)
    quality["regions_confirmed_by_catalogue"] = round(agreement, 4)
    if agreement < MINIMUM_AGREEMENT:
        raise VerificationError(
            f"only {agreement:.0%} of regions show the flare they were selected for: "
            "region numbers or times do not line up, so labels cannot be trusted"
        )

    labelled, discarded = label(observations, flares, coverage, config)
    # source_flare_class describes the future, so it must not travel with the features.
    labelled = labelled.drop(columns="source_flare_class")
    report["rows"]["labelled_dataset"] = {
        "input": len(observations), "discarded": discarded, "kept": len(labelled),
    }  # fmt: skip
    report["targets"], warnings = target_summary(labelled)
    report["warnings"] += warnings
    _write_csv(labelled, output_dir / "labelled_dataset.csv", report)


def _write_csv(frame: pd.DataFrame, path: Path, report: dict) -> None:
    frame.to_csv(path, index=False, date_format="%Y-%m-%dT%H:%M:%SZ")
    report["outputs"].append(path.name)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    report = run()
    log.info("written: %s", ", ".join(report["outputs"]) or "reports only")
    if report["status"] == "blocked":
        log.error("STOPPED: %s", report["reason"])
        sys.exit(2)


if __name__ == "__main__":
    main()
