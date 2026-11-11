"""GCS copies for the data container, adapted from aeroid_model/gcs.py.

The small helper is intentionally duplicated so the data image does not depend on
the training package or PyTorch. Downloads are atomic and cached by GCS generation;
uploads publish the dataset version marker after all other objects succeed.
"""

import json
import logging
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

WORKERS = 16
log = logging.getLogger("aeroid.data.gcs")


class EmptyPrefixError(FileNotFoundError):
    """No objects were found under a requested GCS prefix."""


def is_gcs(path: str | Path) -> bool:
    return str(path).startswith("gs://")


def split_uri(uri: str) -> tuple[str, str]:
    parsed = urlsplit(uri)
    if (parsed.scheme != "gs" or not parsed.netloc or parsed.query or parsed.fragment
            or any(c in parsed.netloc for c in "@:\\ ")
            or "\\" in parsed.path or ".." in parsed.path.split("/")):
        raise ValueError(f"expected gs://bucket[/prefix], got {uri!r}")
    return parsed.netloc, parsed.path.strip("/")


def _client():
    from google.cloud import storage
    return storage.Client()


def download_prefix(uri: str, dest: Path, skip_existing: bool = True) -> Path:
    """Copy a prefix without accepting partial files as completed downloads.

    Cache metadata lives next to dest, outside the dataset. A changed generation
    is downloaded even if the object has the same size as the cached file.
    """
    bucket_name, prefix = split_uri(uri)
    bucket = _client().bucket(bucket_name)
    listing_prefix = f"{prefix}/" if prefix else ""
    blobs = [b for b in bucket.list_blobs(prefix=listing_prefix)
             if not b.name.endswith("/")]
    if not blobs:
        raise EmptyPrefixError(f"nothing found under {uri}")
    dest.mkdir(parents=True, exist_ok=True)
    cache_path = dest.parent / f".{dest.name}-gcs-cache.json"
    try:
        cache = json.loads(cache_path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        cache = {}
    old_generations = cache.get("generations", {}) if cache.get("uri") == uri else {}

    def fetch(blob):
        relative = blob.name[len(listing_prefix):]
        parts = PurePosixPath(relative).parts
        target = dest / relative
        if (not relative or ".." in parts or "\\" in relative
                or not target.resolve().is_relative_to(dest.resolve())):
            raise ValueError(f"unsafe object path under {uri}: {blob.name!r}")
        generation = str(blob.generation)
        if (skip_existing and old_generations.get(relative) == generation
                and target.is_file() and target.stat().st_size == blob.size):
            return relative, generation, 0
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False) as tmp:
            partial = Path(tmp.name)
        try:
            blob.download_to_filename(partial, if_generation_match=blob.generation)
            if partial.stat().st_size != blob.size:
                raise OSError(f"incomplete download of {blob.name}")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
        return relative, generation, 1

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(fetch, blobs))
    metadata = {"uri": uri, "generations": {name: generation for name, generation, _ in results}}
    # Reconcile the dedicated cache against this complete listing, including
    # files from an interrupted first copy that never wrote a cache index.
    # Otherwise a removed INGEST.json could survive and supply stale provenance.
    for stale in dest.rglob("*"):
        if (stale.is_file() or stale.is_symlink()) and (
                stale.relative_to(dest).as_posix() not in metadata["generations"]):
            stale.unlink()
    # Commit the cache index only after the entire copy succeeds.
    cache_tmp = cache_path.with_suffix(".json.part")
    cache_tmp.write_text(json.dumps(metadata, sort_keys=True))
    cache_tmp.replace(cache_path)
    log.info("GCS: %d objects, %d downloaded from %s", len(blobs),
             sum(copied for _, _, copied in results), uri)
    return dest


def upload_dir(src: Path, uri: str, marker: str = "DATASET_VERSION.json") -> None:
    """Upload a dataset directory; publish its completion marker last.

    This is not a multi-object transaction. Pipeline consumers must wait for the
    preprocessing task to succeed, and writers must not share a destination.
    """
    bucket_name, prefix = split_uri(uri)
    if not src.is_dir():
        raise FileNotFoundError(src)
    files = sorted(p for p in src.rglob("*") if p.is_file())
    marker_path = src / marker
    if not marker_path.is_file():
        raise FileNotFoundError(f"missing completion marker: {marker_path}")
    bucket = _client().bucket(bucket_name)

    def push(path: Path):
        relative = path.relative_to(src).as_posix()
        name = f"{prefix}/{relative}" if prefix else relative
        bucket.blob(name).upload_from_filename(path)

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(push, [p for p in files if p != marker_path]))
    push(marker_path)
    log.info("GCS: uploaded %d files from %s to %s", len(files), src, uri)
