"""Stage 1: obtain the FGVC-Aircraft archive, verify it, and extract it to data/raw.

Writes data/raw/INGEST.json recording where the data came from and whether the
archive checksum was verified. Running twice is a no-op once the data is in place.
"""

import tarfile
import urllib.request
from pathlib import Path

from aeroid_data_pipeline.common import (
    ARCHIVE_NAME,
    DATASET_NAME,
    EXPECTED_IMAGES,
    EXPECTED_MD5,
    SOURCE_URL,
    count_images,
    file_digest,
    log,
    read_json,
    utc_now,
    write_json,
)


def download_archive(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    log.info("downloading %s -> %s", url, destination)
    with urllib.request.urlopen(url) as response, partial.open("wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while chunk := response.read(1 << 20):
            out.write(chunk)
            done += len(chunk)
            if done % (256 << 20) < (1 << 20):
                log.info("  %d / %d MB", done >> 20, total >> 20)
    partial.rename(destination)


def extract_archive(archive: Path, raw_dir: Path) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    log.info("extracting %s -> %s (this takes a minute or two)", archive.name, raw_dir)
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(raw_dir, filter="data")


def ingest(data_dir: Path, archive: Path | None = None, download: bool = False,
           force: bool = False) -> dict:
    raw_dir = data_dir / "raw"
    images_dir = raw_dir / DATASET_NAME / "data" / "images"
    record_path = raw_dir / "INGEST.json"
    archive = archive or data_dir / "archive" / ARCHIVE_NAME

    existing = read_json(record_path)
    if existing and not force and count_images(images_dir) == EXPECTED_IMAGES:
        log.info("raw dataset already ingested (%d images, archive_verified=%s); "
                 "pass --force to redo", EXPECTED_IMAGES, existing.get("archive_verified"))
        return existing

    if not archive.is_file() and download:
        download_archive(SOURCE_URL, archive)

    archive_md5 = None
    if archive.is_file():
        log.info("verifying MD5 of %s", archive)
        archive_md5 = file_digest(archive, "md5")
        if archive_md5 != EXPECTED_MD5:
            raise SystemExit(f"checksum mismatch for {archive}: got {archive_md5}, "
                             f"expected {EXPECTED_MD5}. Re-download the archive.")
        log.info("checksum OK: %s", archive_md5)

    found = count_images(images_dir)
    if found != EXPECTED_IMAGES or force:
        if not archive.is_file():
            raise SystemExit(
                f"found {found} images under {images_dir} and no archive at {archive}. "
                f"Place {ARCHIVE_NAME} there, pass --archive <path>, or pass --download.")
        extract_archive(archive, raw_dir)
        found = count_images(images_dir)
        if found != EXPECTED_IMAGES:
            raise SystemExit(f"expected {EXPECTED_IMAGES} images after extraction, found {found}")
        log.info("extracted %d images", found)
    else:
        log.info("found %d images already extracted under %s", found, images_dir)
        if archive_md5 is None:
            log.warning("archive not available, so the extracted data could not be "
                        "checksum-verified; INGEST.json records archive_verified=false")

    record = {
        "dataset": DATASET_NAME,
        "source_url": SOURCE_URL,
        "archive": str(archive) if archive.is_file() else None,
        "archive_md5": archive_md5,
        "archive_md5_expected": EXPECTED_MD5,
        "archive_verified": archive_md5 == EXPECTED_MD5,
        "image_count": found,
        "ingested_at": utc_now(),
    }
    write_json(record_path, record)
    log.info("wrote %s", record_path)
    return record
