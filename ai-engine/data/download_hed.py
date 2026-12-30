"""Collect the SHARP/HED prepared datasets (Li et al. 2024, Zenodo 10.5281/zenodo.13734431).

Source: the authors' own GitHub repository, pinned to one commit so that the bytes cannot
change. The SHARP_CV and HED_CV folders are deliberately not collected: they were normalized
with statistics from the whole dataset before splitting, which leaks test data into training.
"""

from urllib.parse import quote

from data.common import Collector, http_client, run_cli

COMMIT = "9c8bda31f96abba549dfab6eed908c861324ab01"
BASE_URL = f"https://raw.githubusercontent.com/wangquanba/Solar-flare-prediction-model/{COMMIT}"
FOLDER = (
    "The data for  Prediction of Large Solar Flares "  # the double space is in the original
    "Based on SHARP and HED Magnetic Field Parameters"
)
# local file name: (path in the repository, SHA-256 of that file at COMMIT)
FILES = {
    "HED parameters.csv": (
        f"{FOLDER}/HED parameters.csv",
        "4402f4c6de82af4e01f863367483be6e0d5c8897b7a9f171f1776e4fb6b546b2",
    ),
    "SHARP parameters.csv": (
        f"{FOLDER}/SHARP parameters.csv",
        "4b79f1ed63fac97829bfc969dfad35a117e9d55dc04b9d737f33721cb4a8f704",
    ),
    "README.md": ("README.md", "e88dc7835d08ff7c08ebbcdaef9c9aa888b8fac6ede20b365bf8bb2ec8590666"),
    "LICENSE": ("LICENSE", "a2010f343487d3f7618affe54f789f5487602331c0a8d03f49e9a7c547cf0499"),
}


def main() -> None:
    with http_client() as client:
        collector = Collector("hed", client)
        for filename, (path, sha256) in FILES.items():
            collector.fetch(f"{BASE_URL}/{quote(path)}", filename, ("sha256", sha256))


if __name__ == "__main__":
    run_cli(main)
