"""Download and validation behaviour, against a fake server. No network, no real data."""

import hashlib
import io
import shutil
import tarfile

import httpx
import pandas as pd
import pytest

from data.common import METADATA_DIR, Collector, DownloadError, read_json
from data.dataset_inspector import inspect_all, inspect_archive
from data.download_goes import METADATA_FILE, latest_release
from data.download_goes import collect as collect_goes
from data.download_sharp import collect as collect_sharp
from data.validation import validate_table

SCHEMAS = read_json(METADATA_DIR / "dataset_schema.json")["tables"]


def collector(tmp_path, handler, dataset="hed"):
    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    return Collector(dataset, client, tmp_path / "raw", tmp_path / "metadata")


def entries(tmp_path):
    return read_json(tmp_path / "metadata" / "download_log.json")


def test_download_is_verified_logged_and_read_only(tmp_path):
    body = b"real bytes"
    c = collector(tmp_path, lambda _: httpx.Response(200, content=body))
    path = c.fetch("https://x.test/a.csv", "a.csv", ("sha256", hashlib.sha256(body).hexdigest()))
    assert path.read_bytes() == body
    assert not path.stat().st_mode & 0o222
    (entry,) = entries(tmp_path)
    assert entry["status"] == "ok" and entry["source_url"] == "https://x.test/a.csv"
    assert entry["sha256"] == hashlib.sha256(body).hexdigest()
    assert entry["finished_at"].endswith("Z")


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx.Response(404), None),
        (httpx.Response(200, content=b""), None),
        (httpx.Response(200, content=b"tampered"), ("md5", "0" * 32)),
        (httpx.Response(200, content=b"short", headers={"content-length": "99"}), None),
    ],
)
def test_bad_download_leaves_no_file_and_is_logged(tmp_path, response, expected):
    c = collector(tmp_path, lambda _: response)
    with pytest.raises(DownloadError):
        c.fetch("https://x.test/a.csv", "a.csv", expected)
    assert [p for p in (tmp_path / "raw").rglob("*") if p.is_file()] == []
    assert entries(tmp_path)[0]["status"] == "failed"


def test_existing_file_is_never_overwritten(tmp_path):
    c = collector(tmp_path, lambda _: httpx.Response(200, content=b"v1"))
    path = c.fetch("https://x.test/a.csv", "a.csv")
    c.fetch("https://x.test/a.csv", "a.csv")  # verified, not downloaded again
    assert len(entries(tmp_path)) == 1
    path.chmod(0o644)
    path.write_bytes(b"edited")
    with pytest.raises(DownloadError, match="not overwritten"):
        c.fetch("https://x.test/a.csv", "a.csv")
    assert path.read_bytes() == b"edited"


def test_goes_picks_the_newest_release(tmp_path):
    name = "sci_xrsf-l2-flrpt_geo_s19950103_e{}_v{}.csv"
    names = [name.format("20261213", "1-0-0"), name.format("20251215", "1-0-1")]
    newest = name.format("20261213", "1-0-1")
    listing = "".join(f'<a href="{n}">{n}</a>' for n in [*names, newest])
    assert latest_release(listing)[0] == newest

    def handler(request):
        return httpx.Response(200, text=listing if request.url.path.endswith("/") else "x")

    collect_goes(collector(tmp_path, handler, "goes"), "https://x.test/csv/")
    folder = tmp_path / "raw/goes/s19950103_e20261213_v1-0-1"
    assert {p.name for p in folder.iterdir()} == {newest, METADATA_FILE}


def test_sharp_lists_first_and_verifies_dataverse_checksum(tmp_path, capsys):
    body = b"archive"
    file = {
        "id": 7,
        "filename": "partition1.tar.gz",
        "filesize": len(body),
        "checksum": {"type": "MD5", "value": hashlib.md5(body).hexdigest()},
    }
    listing = {"data": {"latestVersion": {"files": [{"dataFile": file}]}}}

    def handler(request):
        if "/access/datafile/7" in request.url.path:
            return httpx.Response(200, content=body)
        return httpx.Response(200, json=listing)

    c = collector(tmp_path, handler, "sharp")
    collect_sharp(c, None, False, "https://x.test/api")
    assert "partition1" in capsys.readouterr().out and not (tmp_path / "raw").exists()
    collect_sharp(c, "partition1", False, "https://x.test/api")
    assert entries(tmp_path)[0]["source_checksum_verified"] is True


def hed_rows():
    row = dict(AR=11087, level="C", time=201007121036, energy=3.8e22, shear_mean=66.0)
    row |= dict(uj_mean=0.008, uhc_mean=0.014, GBH_MEAN=1e-4, ALP_MEAN=0.1)
    return pd.DataFrame([row, row | {"time": 201007121112}])


def messages(frame, schema="hed"):
    return {(f["check"], f["severity"]) for f in validate_table(frame, SCHEMAS[schema])}


def test_validation_detects_each_problem():
    good = hed_rows()
    assert messages(good) == set()
    assert messages(good.assign(extra=1)) == {("columns", "error")}
    assert messages(good.drop(columns="energy")) == {("columns", "error")}
    assert messages(good.assign(energy=[1e22, None])) == {("missing", "warning")}
    assert messages(good.assign(energy=[1e22, 1e2])) == {("units", "warning")}
    assert messages(good.assign(time=[201007121036, 201013991036])) == {("timestamps", "error")}
    assert messages(good.assign(time=[201007121036, 199007121036])) == {("timestamps", "error")}
    assert messages(good.assign(level=["C", "Q"])) == {("values", "error")}
    assert messages(pd.concat([good, good])) == {("duplicates", "warning")}
    assert messages(good.assign(time=201007121036, energy=[1e22, 2e22])) == {
        ("duplicates", "error")
    }


def test_inspector_detects_a_modified_file(tmp_path):
    (tmp_path / "metadata").mkdir()
    for name in ("dataset_schema.json", "dataset_sources.json"):
        shutil.copy(METADATA_DIR / name, tmp_path / "metadata")
    body = hed_rows().to_csv(index=False).encode()
    c = collector(tmp_path, lambda _: httpx.Response(200, content=body))
    path = c.fetch("https://x.test/f", "HED parameters.csv")
    (file,) = inspect_all(tmp_path / "raw", tmp_path / "metadata")["files"]
    assert file["records"] == 2 and file["findings"] == []
    path.chmod(0o644)
    path.write_bytes(body + b"\n")
    (file,) = inspect_all(tmp_path / "raw", tmp_path / "metadata")["files"]
    assert file["findings"][0]["message"] == "changed since download"


def test_corrupted_archive_is_detected(tmp_path):
    path = tmp_path / "p.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        for i in range(3):
            body = (b"Timestamp\tUSFLUX\n" + b"2012-01-01 00:00:00\t1.5\n") * 1
            info = tarfile.TarInfo(f"{i}.csv")
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
    report = inspect_archive(path)
    assert report["time_series_files"] == 3
    assert report["columns"] == [["Timestamp", "USFLUX"]]
    path.write_bytes(path.read_bytes()[:-40])
    assert inspect_archive(path)["findings"][0]["check"] == "corrupted"


def test_metadata_files_agree():
    features = read_json(METADATA_DIR / "feature_descriptions.json")["features"]
    described = {(f["dataset"], f["column"]): f["unit"] for f in features}
    for dataset, schema in SCHEMAS.items():
        for column, spec in schema["columns"].items():
            if spec["type"] == "float" and column != "active_region":
                assert described[dataset, column] == spec["unit"], (dataset, column)
