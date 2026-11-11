"""Constants and helpers shared by the ingest and preprocess stages."""

import hashlib
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

DATASET_NAME = "fgvc-aircraft-2013b"
ARCHIVE_NAME = f"{DATASET_NAME}.tar.gz"
SOURCE_URL = f"https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft/archives/{ARCHIVE_NAME}"
# MD5 of the official archive. Matches the checksum used by torchvision's R loader
# and the archive validated in notebooks/01_fgvc_aircraft_exploration.ipynb.
EXPECTED_MD5 = "d4acdd33327262359767eeaa97a4f732"
EXPECTED_IMAGES = 10_000
BANNER_HEIGHT = 20  # copyright strip at the bottom of every image
SPLITS = ("train", "val", "test")
LEVELS = ("variant", "family", "manufacturer")
CLASS_FILES = {"variant": "variants.txt", "family": "families.txt",
               "manufacturer": "manufacturers.txt"}

log = logging.getLogger("aeroid.data")


def default_data_dir() -> str | Path:
    """Resolve the data directory: $AEROID_DATA_DIR, else <repo>/data, else ./data."""
    env = os.environ.get("AEROID_DATA_DIR")
    if env:
        # Keep gs:// intact; pathlib would normalize it into the local path gs:/.
        return env if env.startswith("gs://") else Path(env)
    for parent in Path(__file__).resolve().parents:
        if (parent / "src" / "data_pipeline" / "pyproject.toml").is_file():
            return parent / "data"
    return Path.cwd() / "data"


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def read_json(path: Path):
    return json.loads(path.read_text()) if path.is_file() else None


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")


def file_digest(path: Path, algorithm: str = "md5", chunk_size: int = 1 << 20) -> str:
    digest = hashlib.new(algorithm)
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def count_images(images_dir: Path) -> int:
    if not images_dir.is_dir():
        return 0
    return sum(1 for p in images_dir.iterdir() if p.suffix == ".jpg")
