"""Contribute portal: upload labelled aircraft photos for the AeroID 2026 dataset.

A contributor drops photos on /contribute, picks the aircraft type from the 100
FGVC-Aircraft variants plus the newer types in extra_classes.json (or "other"), types the registration, and uploads. Each photo
is stored untouched next to a JSON label record (see storage.py). The data pipeline's
`convert-2026` command later turns the records into FGVC-style label files.

Routes:
  GET  /contribute/config         aircraft types for the search box, upload limits
  GET  /contribute/registration   one typed registration -> its stored form, and its
                                  aircraft type when the aircraft database knows it
  GET  /contribute/names          the contributor names to pick from
  GET  /contribute/registrations  registrations saved so far -> their aircraft type
  POST /contribute                one photo and its labels

Access: the last three routes need the group's shared passcode in the
X-Contribute-Passcode header. Uploads also need X-Contribute-Name, which must be
one of the names on the contributor list (see contributors.py): a name is picked,
never typed, so it is always spelled the same.
"""

import asyncio
import hashlib
import io
import re
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from PIL import Image

from aeroid_app import contributors, gallery, registration_types, taxonomy
from aeroid_app.log import log_event
from aeroid_app.registration import normalize
from aeroid_app.storage import get_store, record_type

MAX_UPLOAD_BYTES = 30 * 1024 * 1024  # camera originals are larger than the 10 MB /predict limit
EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}  # Pillow format -> file extension
CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
LEGIBILITY = {"yes", "partial", "no"}
EXIF_DATETIME_ORIGINAL, EXIF_DATETIME, EXIF_IFD = 0x9003, 0x0132, 0x8769

router = APIRouter()


def check_passcode(passcode: str | None) -> None:
    if not contributors.passcode_ok(passcode):
        raise HTTPException(401, "That passcode is not right.")


def contributor(passcode: str | None, name: str | None) -> str:
    """The contributor's name exactly as it is on the list, after checking the passcode."""
    check_passcode(passcode)
    if name not in contributors.names():
        raise HTTPException(403, "Pick your name from the list.")
    return name


def image_id_for(sha256: str) -> str:
    """The id comes from the file's content, so the same photo always gets the same id
    and two people uploading at once can never be handed the same one."""
    return "f" + sha256[:8]


def inspect_image(data: bytes) -> tuple[str, int, int, str | None]:
    """Return (extension, width, height, capture time) or reject the file."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()  # reads the whole file; raises on a truncated or corrupt image
        # verify() leaves the image unusable, so open it again to read its details.
        with Image.open(io.BytesIO(data)) as image:
            fmt, (width, height) = image.format, image.size
            exif = image.getexif()
            captured = exif.get_ifd(EXIF_IFD).get(EXIF_DATETIME_ORIGINAL) or exif.get(EXIF_DATETIME)
    except Exception as error:  # Pillow raises many different types for unreadable files
        raise HTTPException(400, "Could not read the image.") from error
    if fmt not in EXTENSIONS:
        raise HTTPException(415, "Please upload a JPEG, PNG or WebP image.")
    return EXTENSIONS[fmt], width, height, str(captured).strip() if captured else None


def clean_text(value: str | None, limit: int) -> str:
    """Collapse whitespace and drop control characters from a typed field."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", value or "")).strip()[:limit]


@router.get("/contribute/config")
def config() -> dict:
    return {"max_upload_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
            "other": taxonomy.OTHER,
            "classes": taxonomy.load_classes()}


@router.get("/contribute/registration")
def registration(value: str) -> dict:
    try:
        stored, recognised = normalize(value)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return {"registration": stored, "recognised": recognised,
            "types": registration_types.lookup(stored)}


@router.get("/contribute/names")
def names(x_contribute_passcode: str | None = Header(default=None)) -> dict:
    try:
        check_passcode(x_contribute_passcode)
        return {"names": contributors.names()}
    except HTTPException as error:
        log_event("contribute_rejected", severity="WARNING", status=error.status_code,
                  reason=error.detail)
        raise


@router.get("/contribute/registrations")
def registrations(x_contribute_passcode: str | None = Header(default=None)) -> dict:
    check_passcode(x_contribute_passcode)
    return get_store().known_registrations()


@router.post("/contribute")
async def contribute(
    file: UploadFile = File(...),
    variant: str = Form(...),
    other_type: str = Form(""),
    registration: str = Form(""),
    reg_legible: str = Form(""),
    show_in_gallery: bool = Form(False, alias="gallery"),
    x_contribute_passcode: str | None = Header(default=None),
    x_contribute_name: str | None = Header(default=None),
) -> dict:
    try:
        photographer = contributor(x_contribute_passcode, x_contribute_name)
        record, data = await build_record(file, photographer, variant, other_type,
                                          registration, reg_legible)
    except HTTPException as error:
        log_event("contribute_rejected", severity="WARNING", status=error.status_code,
                  reason=error.detail)
        raise

    store = get_store()
    warnings = []
    previous = store.read_record(record["image_id"])
    if previous and previous.get("sha256") != record["sha256"]:
        # Two different files sharing the first 32 bits of their hash. Not expected at
        # this dataset's size; refuse rather than overwrite someone's photo.
        raise HTTPException(409, "Another photo already uses this id. Tell the team.")
    if record["registration"]:
        known = store.known_registrations().get(record["registration"])
        if known and known != record_type(record) and not previous:
            warnings.append(f"{record['registration']} was saved earlier as {known}.")
    store.save(record, data, CONTENT_TYPES[record["image"].rsplit(".", 1)[1]])
    # The contributor's choice, made again with every upload of the photo.
    if show_in_gallery:
        await asyncio.to_thread(gallery.publish, store, record, data)
    elif previous:
        gallery.withdraw(store, record["image_id"])
    log_event("contribution", image_id=record["image_id"], photographer=photographer,
              variant=record["variant"],
              has_registration=record["registration"] is not None,
              duplicate=previous is not None, image_bytes=len(data))
    return {"image_id": record["image_id"], "duplicate": previous is not None,
            "registration": record["registration"], "variant": record["variant"],
            "warnings": warnings}


async def build_record(file: UploadFile, photographer: str, variant: str, other_type: str,
                       registration: str, reg_legible: str) -> tuple[dict, bytes]:
    """Validate every field and return the label record with the image bytes.
    `photographer` is a name from the contributor list, never something typed."""
    other_type = clean_text(other_type, 80)
    if variant == taxonomy.OTHER:
        if not other_type:
            raise HTTPException(422, "Type the aircraft for “Other / not listed”.")
    elif variant in taxonomy.variants():
        other_type = ""
    else:
        raise HTTPException(422, "Choose the aircraft type from the list.")

    if registration.strip():
        try:
            registration, recognised = normalize(registration)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        reg_legible = reg_legible or "yes"
        if reg_legible not in LEGIBILITY - {"no"}:
            raise HTTPException(422, "reg_legible must be yes or partial when a registration is given.")
    else:
        registration, recognised, reg_legible = None, None, "no"

    data = await file.read()
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"Image is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    extension, width, height, captured_at = inspect_image(data)

    sha256 = hashlib.sha256(data).hexdigest()
    image_id = image_id_for(sha256)
    return {
        "image_id": image_id,
        "image": f"{image_id}.{extension}",
        "original_filename": clean_text(Path(file.filename or "upload").name, 200),
        "variant": variant,
        "other_type": other_type or None,
        "registration": registration,
        "reg_recognised": recognised,
        "reg_legible": reg_legible,
        "photographer": photographer,
        "uploaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "captured_at": captured_at,
        "sha256": sha256,
        "width": width,
        "height": height,
        "bytes": len(data),
    }, data
