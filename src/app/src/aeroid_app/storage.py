"""Where contributed photos and their label records are kept.

One setting picks the place:
  AEROID_2026_URI   a folder, local path or gs:// URI
                     (Cloud Run: gs://ac215-aeroid-data/aeroid_2026)
Without it the store is <data dir>/aeroid_2026, so the app works on a laptop with no
cloud access. Both backends hold the same flat layout:

  uploads/<image_id>.<ext>    the original file, byte for byte
  uploads/<image_id>.json     its label record
  contributors.json           who may upload (see contributors.py)
  gallery/                    public copies of the photos chosen for it (see gallery.py)

The data pipeline's `convert-2026` command reads this folder and writes the
FGVC-style dataset next to it.
"""

import json
import os
from functools import lru_cache
from pathlib import Path

from aeroid_app.model import data_dir, is_gcs

UPLOADS = "uploads"


class LocalBackend:
    def __init__(self, root: Path):
        self.root = root

    def write(self, name: str, data: bytes, content_type: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary name first so a crash never leaves half a file.
        partial = path.with_name(path.name + ".part")
        partial.write_bytes(data)
        partial.replace(path)

    def read(self, name: str) -> bytes | None:
        path = self.root / name
        return path.read_bytes() if path.is_file() else None

    def delete(self, name: str) -> None:
        (self.root / name).unlink(missing_ok=True)

    def list_names(self, prefix: str, suffix: str) -> list[str]:
        folder = self.root / prefix
        if not folder.is_dir():
            return []
        return sorted(f"{prefix}/{p.name}" for p in folder.iterdir()
                      if p.is_file() and p.name.endswith(suffix))


class GcsBackend:
    def __init__(self, uri: str):
        from google.cloud import storage

        bucket, _, prefix = uri[len("gs://"):].partition("/")
        self.bucket = storage.Client().bucket(bucket)
        self.prefix = prefix.strip("/")

    def _name(self, name: str) -> str:
        return f"{self.prefix}/{name}" if self.prefix else name

    def write(self, name: str, data: bytes, content_type: str) -> None:
        self.bucket.blob(self._name(name)).upload_from_string(data, content_type=content_type)

    def read(self, name: str) -> bytes | None:
        blob = self.bucket.blob(self._name(name))
        return blob.download_as_bytes() if blob.exists() else None

    def delete(self, name: str) -> None:
        blob = self.bucket.blob(self._name(name))
        if blob.exists():
            blob.delete()

    def list_names(self, prefix: str, suffix: str) -> list[str]:
        start = self._name(prefix) + "/"
        strip = len(self._name(""))
        return sorted(b.name[strip:] for b in self.bucket.list_blobs(prefix=start)
                      if b.name.endswith(suffix))


class UploadStore:
    """Saves photos and label records, and remembers which registration is which type."""

    def __init__(self, backend):
        self.backend = backend
        self._known: dict[str, str] | None = None  # registration -> variant, loaded on first use

    def read_record(self, image_id: str) -> dict | None:
        raw = self.backend.read(f"{UPLOADS}/{image_id}.json")
        return json.loads(raw) if raw else None

    def save(self, record: dict, image: bytes, content_type: str) -> None:
        """Image first, record second: a record always points at a stored image."""
        self.backend.write(f"{UPLOADS}/{record['image']}", image, content_type)
        self.backend.write(f"{UPLOADS}/{record['image_id']}.json",
                           (json.dumps(record, indent=2) + "\n").encode(), "application/json")
        if record.get("registration") and self._known is not None:
            self._known[record["registration"]] = record_type(record)

    def known_registrations(self) -> dict[str, str]:
        """registration -> aircraft type, from every record saved so far.

        Read once and then kept in memory. With several server instances an
        instance can miss the others' newest uploads; this only feeds suggestions
        and warnings, and `convert-2026` re-checks every record."""
        if self._known is None:
            known = {}
            for name in self.backend.list_names(UPLOADS, ".json"):
                record = json.loads(self.backend.read(name) or b"{}")
                if record.get("registration"):
                    known[record["registration"]] = record_type(record)
            self._known = known
        return self._known


def record_type(record: dict) -> str:
    """The listed variant, or "other: <typed name>" for aircraft outside the 100 classes."""
    if record["variant"] == "other":
        return f"other: {record.get('other_type') or ''}".strip()
    return record["variant"]


def store_root() -> str:
    return os.environ.get("AEROID_2026_URI") or str(data_dir() / "aeroid_2026")


@lru_cache(maxsize=4)
def _store_for(root: str) -> UploadStore:
    return UploadStore(GcsBackend(root) if is_gcs(root) else LocalBackend(Path(root)))


def get_store() -> UploadStore:
    return _store_for(store_root())
