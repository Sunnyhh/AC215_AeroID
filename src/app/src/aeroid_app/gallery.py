"""The public Gallery: the team's own photos, each with its type and registration.

A contributor chooses per photo, on /contribute, whether it may be shown. Only those photos
get a copy under gallery/ in the upload store, and only that folder is ever served:

  gallery/<image_id>.jpg     a smaller copy without the camera's metadata (no GPS position)
  gallery/<image_id>.json    what the page shows next to it

The originals in uploads/ stay private. Uploading the same photo again without the choice
takes it out of the Gallery.

Routes (public):
  GET /gallery                     every shown photo, newest first
  GET /gallery/photos/<image_id>   the photo
"""

import io
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image, ImageOps

from aeroid_app import taxonomy
from aeroid_app.storage import UploadStore, get_store, store_root

FOLDER = "gallery"
MAX_SIDE = 1280
CACHE_SECONDS = 60  # how long a server keeps the list before reading it again
_cache: dict[str, tuple[float, list[dict]]] = {}

router = APIRouter()


def clear_cache() -> None:
    _cache.clear()


def public_copy(original: bytes) -> bytes:
    """A smaller JPEG of the photo. Only the pixels are copied, so no metadata survives."""
    with Image.open(io.BytesIO(original)) as photo:
        small = ImageOps.exif_transpose(photo).convert("RGB")
    small.thumbnail((MAX_SIDE, MAX_SIDE))
    clean = Image.new("RGB", small.size)
    clean.paste(small)
    out = io.BytesIO()
    clean.save(out, "JPEG", quality=82, optimize=True)
    return out.getvalue()


def publish(store: UploadStore, record: dict, original: bytes) -> None:
    """Photo first, entry second: a listed photo always exists."""
    entry = next((c for c in taxonomy.load_classes() if c["variant"] == record["variant"]), None)
    item = {
        "image_id": record["image_id"],
        "aircraft": entry["label"] if entry else record["other_type"],
        "registration": record["registration"],
        "added_at": record["uploaded_at"],
    }
    name = f"{FOLDER}/{record['image_id']}"
    store.backend.write(f"{name}.jpg", public_copy(original), "image/jpeg")
    store.backend.write(f"{name}.json", json.dumps(item).encode(), "application/json")
    clear_cache()


def withdraw(store: UploadStore, image_id: str) -> None:
    store.backend.delete(f"{FOLDER}/{image_id}.json")
    store.backend.delete(f"{FOLDER}/{image_id}.jpg")
    clear_cache()


@router.get("/gallery")
def gallery() -> list[dict]:
    key = store_root()
    cached = _cache.get(key)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    backend = get_store().backend
    with ThreadPoolExecutor(max_workers=16) as pool:
        raw = list(pool.map(backend.read, backend.list_names(FOLDER, ".json")))
    # A photo withdrawn while the list was being read comes back as None.
    items = sorted((json.loads(r) for r in raw if r), key=lambda i: i["added_at"], reverse=True)
    _cache[key] = (time.monotonic(), items)
    return items


@router.get("/gallery/photos/{image_id}")
def gallery_photo(image_id: str) -> Response:
    photo = get_store().backend.read(f"{FOLDER}/{image_id}.jpg") if re.fullmatch(r"f[0-9a-f]{8}", image_id) else None
    if photo is None:
        raise HTTPException(404, "No such photo.")
    return Response(photo, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=300"})
