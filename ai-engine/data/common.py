"""Shared download core: verified, logged, write-once files.

Guarantees for everything under raw/:
  * a file appears only after it is complete and its size and checksum are verified;
  * an existing file is never overwritten, and is made read-only;
  * every attempt, including failures, is recorded in metadata/download_log.json.
"""

import hashlib
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

import httpx

DATA_DIR = Path(__file__).parent
RAW_DIR = DATA_DIR / "raw"
METADATA_DIR = DATA_DIR / "metadata"
CHUNK_SIZE = 1 << 20

log = logging.getLogger("data")


class DownloadError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, content) -> None:
    """Replace the file atomically, so an interrupted run cannot truncate it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", "utf-8")
    os.replace(temporary, path)


def file_digest(path: Path, algorithm: str = "sha256") -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def http_client() -> httpx.Client:
    return httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(60, connect=15),
        headers={"User-Agent": "solar-sentinel-data-collector/0.1 (research)"},
    )


class Collector:
    """Downloads files for one dataset into raw/<dataset>/ and logs each attempt."""

    def __init__(
        self, dataset: str, client: httpx.Client, raw_dir=RAW_DIR, metadata_dir=METADATA_DIR
    ):
        self.dataset = dataset
        self.client = client
        self.raw_dir = Path(raw_dir)
        self.log_path = Path(metadata_dir) / "download_log.json"

    def _entries(self) -> list[dict]:
        return read_json(self.log_path) if self.log_path.exists() else []

    def _record(self, **entry) -> None:
        write_json(self.log_path, [*self._entries(), {"dataset": self.dataset, **entry}])

    def fetch(self, url: str, filename: str, expected: tuple[str, str] | None = None) -> Path:
        """Download url to raw/<dataset>/<filename>.

        expected is (algorithm, hex digest) as published by the source, if it publishes one.
        """
        target = self.raw_dir / self.dataset / filename
        relative = target.relative_to(self.raw_dir).as_posix()
        if target.exists():
            self._verify_existing(target, relative, expected)
            log.info("already collected, verified: %s", relative)
            return target

        started = utc_now()
        partial = target.with_name(target.name + ".part")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            details = self._stream(url, partial, expected)
            partial.chmod(0o444)
            os.replace(partial, target)
        except (httpx.HTTPError, OSError, DownloadError) as error:
            partial.unlink(missing_ok=True)
            reason = f"{type(error).__name__}: {error}"
            self._record(
                status="failed", file=relative, source_url=url, started_at=started,
                finished_at=utc_now(), error=reason,
            )  # fmt: skip
            raise DownloadError(f"{url}: {reason}") from error
        self._record(
            status="ok", file=relative, source_url=url, started_at=started,
            finished_at=utc_now(), **details,
        )  # fmt: skip
        log.info("downloaded %s (%d bytes)", relative, details["bytes"])
        return target

    def record_failure(self, url: str, error: Exception) -> None:
        """Log a failure that happened before any file could be requested."""
        now = utc_now()
        self._record(
            status="failed", file=None, source_url=url, started_at=now,
            finished_at=now, error=f"{type(error).__name__}: {error}",
        )  # fmt: skip

    def _stream(self, url: str, partial: Path, expected) -> dict:
        size = 0
        sha256 = hashlib.sha256()
        published = hashlib.new(expected[0]) if expected else None
        with self.client.stream("GET", url) as response, partial.open("wb") as output:
            response.raise_for_status()
            for chunk in response.iter_bytes(CHUNK_SIZE):
                output.write(chunk)
                sha256.update(chunk)
                if published:
                    published.update(chunk)
                size += len(chunk)
            headers = response.headers
        # Content-Length describes the encoded body, so compare it only when not compressed.
        length = headers.get("content-length")
        if length and "content-encoding" not in headers and int(length) != size:
            raise DownloadError(f"incomplete: received {size} of {length} bytes")
        if size == 0:
            raise DownloadError("empty response")
        if published and published.hexdigest() != expected[1].lower():
            raise DownloadError(f"{expected[0]} mismatch: got {published.hexdigest()}")
        return {
            "final_url": str(response.url),
            "bytes": size,
            "sha256": sha256.hexdigest(),
            "source_checksum_verified": bool(published),
            "http_last_modified": headers.get("last-modified"),
        }

    def _verify_existing(self, target: Path, relative: str, expected) -> None:
        if expected:
            matches = file_digest(target, expected[0]) == expected[1].lower()
        else:
            logged = logged_sha256(self._entries()).get(relative)
            matches = logged is not None and file_digest(target) == logged
        if not matches:
            raise DownloadError(
                f"{relative} exists but does not match its recorded checksum. "
                "It was not overwritten: move it away and download again."
            )


def logged_sha256(entries: list[dict]) -> dict[str, str]:
    """Map each collected file to the checksum recorded when it was last downloaded."""
    return {e["file"]: e["sha256"] for e in entries if e["status"] == "ok"}


def run_cli(main) -> None:
    """Run a downloader and turn expected failures into a message and exit code 1."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        main()
    except DownloadError as error:
        log.error("%s", error)
        raise SystemExit(1) from None
