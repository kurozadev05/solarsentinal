"""Preprocessing rules, checked with small synthetic tables in temporary folders."""

import json
import shutil

import pandas as pd
import pytest
import xarray as xr

from data.common import METADATA_DIR, file_digest, read_json, write_json
from preprocessing import VerificationError
from preprocessing.cleaning import clean_table, normalize_regions, normalize_units, to_utc
from preprocessing.labelling import TARGETS, LabelConfig, label
from preprocessing.pipeline import run
from preprocessing.readers import read_goes_netcdf, verify

SCHEMAS = read_json(METADATA_DIR / "dataset_schema.json")["tables"]
GOES = SCHEMAS["goes_flare_report"]
COVERAGE = (pd.Timestamp("2010-01-01", tz="UTC"), pd.Timestamp("2020-01-01", tz="UTC"))
NO_LAG = LabelConfig(availability_lag=pd.Timedelta(0))
HOUR = pd.Timedelta(hours=1)
T0 = pd.Timestamp("2012-03-01 00:00", tz="UTC")


def observed(*times, region=11429):
    frame = pd.DataFrame({"active_region": region, "observation_time_utc": list(times)})
    return frame.astype({"active_region": "Int64"})


def flares(*rows):
    """rows: (start, class, region or None[, duration])"""
    table = [
        (region, start, start + (rest[0] if rest else HOUR), klass)
        for start, klass, region, *rest in rows
    ]
    names = ["active_region", "start_time_utc", "end_time_utc", "flare_class"]
    return pd.DataFrame(table, columns=names).astype({"active_region": "Int64"})


def targets(observations, catalogue, config=NO_LAG):
    labelled, _ = label(observations, catalogue, COVERAGE, config)
    return labelled[list(TARGETS)].astype(object).where(labelled[list(TARGETS)].notna(), None)


# --- labels -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("klass", "expected"),
    [("X1.0", [1, 1, 1]), ("M9.9", [1, 1, 0]), ("C1.0", [1, 0, 0]), ("B9.9", [0, 0, 0])],
)
def test_stronger_classes_satisfy_weaker_thresholds(klass, expected):
    result = targets(observed(T0), flares((T0 + HOUR, klass, 11429)))
    assert result.iloc[0].tolist() == expected


@pytest.mark.parametrize(
    ("offset", "expected"),
    [("-1s", 0), ("0s", 0), ("1s", 1), ("24h", 1), ("86401s", 0)],
)
def test_window_boundaries(offset, expected):
    catalogue = flares((T0 + pd.Timedelta(offset), "M1.0", 11429))
    assert targets(observed(T0), catalogue)["target_m_24h"].item() == expected


def test_start_time_decides_not_peak_or_end():
    # Already in progress at the prediction time: flagged, but not a future flare.
    running = flares((T0 - HOUR, "X1.0", 11429, 3 * HOUR))
    labelled, _ = label(observed(T0), running, COVERAGE, NO_LAG)
    assert labelled["target_x_24h"].item() == 0 and labelled["flare_in_progress"].item()
    # Starts just inside the window and ends outside it: counts.
    late = flares((T0 + 23 * HOUR, "X1.0", 11429, 5 * HOUR))
    assert targets(observed(T0), late)["target_x_24h"].item() == 1


def test_overlapping_flares_use_the_strongest_that_starts_in_the_window():
    catalogue = flares(
        (T0 + 1 * HOUR, "C5.0", 11429, 6 * HOUR),
        (T0 + 2 * HOUR, "M2.0", 11429, HOUR),
        (T0 + 3 * HOUR, "C1.0", 11429, HOUR),
        (T0 - 1 * HOUR, "X2.0", 11429, 6 * HOUR),
    )
    assert targets(observed(T0), catalogue).iloc[0].tolist() == [1, 1, 0]


def test_flares_of_other_regions_do_not_count():
    assert targets(observed(T0), flares((T0 + HOUR, "X1.0", 11430))).iloc[0].tolist() == [0, 0, 0]


def test_unattributed_flare_makes_negatives_uncertain_but_not_positives():
    catalogue = flares((T0 + HOUR, "M1.0", None), (T0 + HOUR, "C1.0", 11429))
    assert targets(observed(T0), catalogue).iloc[0].tolist() == [1, None, 0]


def test_lag_moves_the_window_past_the_averaging_period():
    catalogue = flares((T0 + pd.Timedelta(minutes=8), "M1.0", 11429))
    assert targets(observed(T0), catalogue, LabelConfig())["target_m_24h"].item() == 0
    assert targets(observed(T0), catalogue, NO_LAG)["target_m_24h"].item() == 1


def test_windows_outside_the_catalogue_are_discarded_and_counted():
    end = COVERAGE[1]
    frame = observed(end - 25 * HOUR, end - 23 * HOUR)
    labelled, discarded = label(frame, flares((T0, "C1.0", 11429)), COVERAGE, NO_LAG)
    assert len(labelled) == 1 and discarded["label_window_outside_catalogue"] == 1


def test_labels_match_a_brute_force_reference():
    import numpy as np

    rng = np.random.default_rng(1)
    minutes = lambda n: pd.to_timedelta(rng.integers(0, 60 * 24 * 20, n), unit="min")  # noqa: E731
    frame = observed(*(T0 + m for m in minutes(150)))
    frame["active_region"] = pd.array(rng.choice([11429, 11430], 150), dtype="Int64")
    catalogue = flares(
        *(
            (T0 + m, k, r)
            for m, k, r in zip(
                minutes(40),
                rng.choice(["B1.0", "C1.0", "M1.0", "X1.0"], 40),
                rng.choice([11429, 11430, 0], 40),
                strict=True,
            )
        )
    )
    catalogue["active_region"] = catalogue["active_region"].replace(0, pd.NA)
    labelled, discarded = label(frame, catalogue, COVERAGE)
    assert len(labelled) + sum(discarded.values()) == len(frame)
    for _, row in labelled.iterrows():
        start = row["prediction_time_utc"]
        window = catalogue[
            (catalogue["start_time_utc"] > start)
            & (catalogue["start_time_utc"] <= start + 24 * HOUR)
        ]
        for name, letters in zip(TARGETS, ("CMX", "MX", "X"), strict=True):
            strong = window[window["flare_class"].str[0].isin(list(letters))]
            own = (strong["active_region"] == row["active_region"]).fillna(False).any()
            unknown = strong["active_region"].isna().any()
            expected = 1 if own else (None if unknown else 0)
            assert (None if pd.isna(row[name]) else row[name]) == expected


# --- cleaning ---------------------------------------------------------------


def hed(times, **overrides):
    values = dict(level="C", energy=3.8e22, shear_mean=66.0, uj_mean=0.008, uhc_mean=0.014)
    values |= dict(GBH_MEAN=1e-4, ALP_MEAN=0.1) | overrides
    frame = pd.DataFrame({"AR": 11429, "time": times}).assign(**values)
    return frame[list(SCHEMAS["hed"]["columns"])]


def test_tai_is_converted_to_utc():
    times = pd.Series(pd.to_datetime(["2012-03-01", "2013-03-01"]))
    assert to_utc(times, "tai").dt.strftime("%H:%M:%S").tolist() == ["23:59:26", "23:59:25"]
    assert to_utc(times, "utc").dt.strftime("%H:%M:%S").tolist() == ["00:00:00"] * 2


def test_region_numbers_get_their_fifth_digit():
    times = pd.Series(pd.to_datetime(["2014-10-22", "2014-10-22", "2000-07-14"], utc=True))
    assert normalize_regions(pd.Series([2192, 12192, 9077]), times).tolist() == [12192, 12192, 9077]


def test_every_discarded_row_has_a_reason_and_input_is_unchanged():
    raw = hed([201203010000, 201203010000, 201203010036, 201203010036, 201203010112, 201213999999])
    raw["energy"] = [1e22, 1e22, 1e22, 2e22, 1.0, 1e22]
    before = raw.copy()
    cleaned, discarded = clean_table(raw, SCHEMAS["hed"], "utc")
    assert discarded == {
        "exact_duplicate": 1,
        "conflicting_duplicate": 2,
        "invalid_timestamp": 1,
        "missing_active_region": 0,
        "implausible_value": 1,
        "no_feature_values": 0,
    }
    assert len(cleaned) == 1 and len(raw) == len(cleaned) + sum(discarded.values())
    pd.testing.assert_frame_equal(raw, before)


def test_missing_values_are_kept_not_imputed():
    raw = hed([201203010000, 201203010036])
    raw.loc[1, "energy"] = None
    cleaned, _ = clean_table(raw, SCHEMAS["hed"], "utc")
    assert cleaned["energy"].isna().tolist() == [False, True]


def test_units_are_converted_only_when_known():
    frame = pd.DataFrame({"flux": [1.0], "current": [2.0], "mystery": [3.0]})
    source = {"flux": "Wb", "current": "A", "mystery": None}
    actions = normalize_units(frame, source, {"flux": "Mx", "current": "A", "mystery": "A"})
    assert frame.iloc[0].tolist() == pytest.approx([1e8, 2.0, 3.0])
    assert "converted" in actions["flux"] and "unchanged" in actions["mystery"]


# --- catalogue and whole pipeline -------------------------------------------


def goes_table(*rows):
    """rows: (start, class, irradiance, region or None)"""
    form = "%Y-%m-%d %H:%M:%S"
    table = []
    for start, klass, irradiance, region in rows:
        row = dict.fromkeys(GOES["columns"])
        row |= dict(start_time=start.strftime(form), flare_class=klass, xrsb_irrad=irradiance)
        row |= dict(time=(start + HOUR / 6).strftime(form), active_region=region)
        row |= dict(end_time=(start + HOUR / 2).strftime(form), xrsb_irrad_source="GOES-15")
        row |= dict(flare_id=start.strftime("%Y%m%d%H%M"))
        table.append(row)
    return pd.DataFrame(table)


@pytest.fixture
def project(tmp_path):
    """A complete raw/ and metadata/ tree. Returns a function that runs the pipeline."""
    raw, metadata, release = tmp_path / "raw", tmp_path / "metadata", "s20100101_e20200101_v1-0-1"
    (raw / "hed").mkdir(parents=True)
    (raw / "goes" / release).mkdir(parents=True)
    metadata.mkdir()
    shutil.copy(METADATA_DIR / "dataset_schema.json", metadata)

    def execute(magnetic_times, catalogue, tamper=False):
        hed(magnetic_times).to_csv(raw / "hed/HED parameters.csv", index=False)
        middle = {
            name: (sum(spec["range"]) / 2 if "range" in spec else None)
            for name, spec in SCHEMAS["sharp_hed"]["columns"].items()
        }
        sharp = pd.DataFrame([middle | {"AR": 11429, "Level": "C", "time": magnetic_times[0]}])
        sharp.to_csv(raw / "hed/SHARP parameters.csv", index=False)
        if catalogue is not None:
            name = f"sci_xrsf-l2-flrpt_geo_{release}.csv"
            catalogue.to_csv(raw / "goes" / release / name, index=False)
        files = [p for p in raw.rglob("*") if p.is_file()]
        write_json(
            metadata / "download_log.json",
            [
                {"status": "ok", "file": p.relative_to(raw).as_posix(), "sha256": file_digest(p)}
                for p in files
            ],
        )
        if tamper:
            path = raw / "hed/HED parameters.csv"
            path.write_text(path.read_text() + "\n")
        before = {p: file_digest(p) for p in files}
        report = run(raw, metadata, tmp_path / "out")
        assert {p: file_digest(p) for p in files} == before  # originals untouched
        return report, tmp_path / "out"

    return execute


TIMES = [201203010000, 201203010036]
CATALOGUE = goes_table(
    (T0 + 5 * HOUR, "M1.5", 1.52e-5, 1429),  # four-digit number, as SWPC may write it
    (T0 + 300 * HOUR, "C1.0", 1.0e-6, None),
)


def test_pipeline_end_to_end(project):
    report, out = project(TIMES, CATALOGUE)
    assert report["status"] == "complete", report.get("reason")
    assert {p.name for p in out.iterdir()} == {
        "cleaned_observations.csv",
        "labelled_dataset.csv",
        "preprocessing_report.json",
        "data_quality_report.json",
    }
    labelled = pd.read_csv(out / "labelled_dataset.csv")
    assert labelled["active_region"].tolist() == [11429, 11429]
    assert labelled[list(TARGETS)].to_numpy().tolist() == [[1, 1, 0]] * 2
    assert report["flares"]["region_numbers_restored_to_five_digits"] == 1
    assert any("target_x_24h has only one class" in w for w in report["warnings"])
    json.loads((out / "data_quality_report.json").read_text())


def test_no_future_information_in_features(project):
    """Changing only what happens after the observations may change targets, nothing else."""
    _, out = project(TIMES, CATALOGUE)
    first = pd.read_csv(out / "labelled_dataset.csv")
    _, out = project(TIMES, goes_table((T0 + 9 * HOUR, "X2.0", 2.0e-4, 11429)))
    second = pd.read_csv(out / "labelled_dataset.csv")
    assert first["target_x_24h"].tolist() != second["target_x_24h"].tolist()
    pd.testing.assert_frame_equal(
        first.drop(columns=list(TARGETS)), second.drop(columns=list(TARGETS))
    )
    assert not [c for c in first if "level" in c or "class" in c]
    assert (first["prediction_time_utc"] > first["observation_time_utc"]).all()


@pytest.mark.parametrize(
    ("catalogue", "reason"),
    [
        (None, "not found"),
        (CATALOGUE.assign(surprise=1), "unexpected columns"),
        (CATALOGUE.drop(columns="start_time"), "missing columns"),
        (CATALOGUE.assign(flare_class="Z1.0"), "missing or unreadable"),
        (CATALOGUE.assign(xrsb_irrad=CATALOGUE["xrsb_irrad"] * 0.7), "disagrees"),
        (CATALOGUE.assign(active_region=9999), "do not line up"),
    ],
)
def test_pipeline_stops_when_labels_cannot_be_verified(project, catalogue, reason):
    project(TIMES, CATALOGUE)  # leaves results that must not survive the failing run
    if catalogue is None:
        report, out = _without_catalogue(project)
    else:
        report, out = project(TIMES, catalogue)
    assert report["status"] == "blocked" and reason in report["reason"]
    assert not (out / "labelled_dataset.csv").exists()
    assert (out / "preprocessing_report.json").exists()


def _without_catalogue(project):
    # The fixture writes the catalogue only when given one, so remove the earlier file.
    out = project(TIMES, CATALOGUE)[1]
    for path in (out.parent / "raw/goes").rglob("*.csv"):
        path.unlink()
    return project(TIMES, None)


def test_pipeline_stops_when_a_raw_file_was_edited(project):
    report, out = project(TIMES, CATALOGUE, tamper=True)
    assert report["status"] == "blocked" and "checksum" in report["reason"]
    assert not (out / "cleaned_observations.csv").exists()


def test_netcdf_reader_matches_the_csv_columns(tmp_path):
    table = CATALOGUE.assign(flare_loc_swpc_hgs_lon=[-30.0, 40.0], flare_loc_swpc_hgs_lat=10.0)
    data = {}
    for name in GOES["columns"]:
        if "_loc_" in name and not name.endswith("source"):
            continue
        values = table[name]
        if name in ("time", "start_time", "end_time"):
            values = pd.to_datetime(values)
        elif GOES["columns"][name]["type"] in ("float", "int"):
            values = values.astype(float)
        else:
            values = values.fillna("").astype(str)
        data[name] = ("flare", values.to_numpy())
    for name in ("flare_loc_swpc_hgs", "flare_loc_xrs_hgs", "flare_loc_xrs_hpc"):
        data[name] = (("flare", "pair"), [[-30.0, 10.0], [40.0, 10.0]])
    path = tmp_path / "flares.nc"
    xr.Dataset(data).to_netcdf(path, engine="h5netcdf")
    frame = read_goes_netcdf(path, GOES)
    assert list(frame) == list(GOES["columns"])
    assert verify(frame, GOES, "nc") is not None
    assert frame["start_time"].tolist() == table["start_time"].tolist()
    assert frame["flare_loc_swpc_hgs_lon"].tolist() == [-30.0, 40.0]
    with pytest.raises(VerificationError):
        verify(frame.assign(extra=1), GOES, "nc")


def test_pipeline_uses_the_start_time_column_not_the_peak(project):
    # Starts at 00:05, before the first prediction time (00:12), but peaks at 00:15.
    early = goes_table(
        (T0 + pd.Timedelta(minutes=5), "X1.0", 1.0e-4, 11429),
        (T0 + 5 * HOUR, "C2.0", 2.0e-6, 11429),
    )
    report, out = project(TIMES, early)
    assert report["status"] == "complete", report.get("reason")
    labelled = pd.read_csv(out / "labelled_dataset.csv")
    assert labelled["target_x_24h"].tolist() == [0, 0]
