"""Collect SWAN-SF, the SHARP multivariate time-series benchmark (10.7910/DVN/EBCFKM).

File names, sizes and checksums are read from the Harvard Dataverse API at run time.
The archives are large, so nothing is downloaded until files are chosen:

    python -m data.download_sharp                        # list the available files
    python -m data.download_sharp --match partition1     # files whose name contains the text
    python -m data.download_sharp --all
"""

import argparse

import httpx

from data.common import Collector, DownloadError, http_client, run_cli

API_URL = "https://dataverse.harvard.edu/api"
DOI = "doi:10.7910/DVN/EBCFKM"


def list_files(client: httpx.Client, api_url: str = API_URL) -> list[dict]:
    response = client.get(f"{api_url}/datasets/:persistentId/", params={"persistentId": DOI})
    response.raise_for_status()
    files = []
    for entry in response.json()["data"]["latestVersion"]["files"]:
        data_file = entry["dataFile"]
        folder = entry.get("directoryLabel")
        name = data_file.get("originalFileName") or data_file["filename"]
        # Dataverse converts some tables. Ask for the original upload, whose size and
        # checksum can differ from those of the converted copy.
        converted = "originalFileFormat" in data_file
        checksum = data_file.get("checksum")
        files.append(
            {
                "name": f"{folder}/{name}" if folder else name,
                "url": f"{api_url}/access/datafile/{data_file['id']}"
                + ("?format=original" if converted else ""),
                "bytes": data_file.get("originalFileSize") or data_file.get("filesize", 0),
                "checksum": None
                if converted or not checksum
                else (checksum["type"].replace("-", "").lower(), checksum["value"]),
            }
        )
    return files


def collect(collector: Collector, match: str | None, everything: bool, api_url=API_URL) -> None:
    try:
        files = list_files(collector.client, api_url)
    except (httpx.HTTPError, KeyError, ValueError) as error:
        collector.record_failure(f"{api_url}/datasets/:persistentId/?persistentId={DOI}", error)
        raise DownloadError(f"cannot list {DOI}: {type(error).__name__}: {error}") from error
    for file in files:
        print(f"{file['bytes'] / 1e6:10.1f} MB  {file['name']}")
    if not (match or everything):
        print("Nothing downloaded. Choose files with --match TEXT or --all.")
        return
    selected = [f for f in files if everything or match.lower() in f["name"].lower()]
    if not selected:
        raise DownloadError(f"no file name contains {match!r}")
    for file in selected:
        collector.fetch(file["url"], file["name"], file["checksum"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--match", help="download files whose name contains this text")
    choice.add_argument("--all", action="store_true", help="download every file")
    arguments = parser.parse_args()
    with http_client() as client:
        collect(Collector("sharp", client), arguments.match, arguments.all)


if __name__ == "__main__":
    run_cli(main)
