"""Turn contributed photos into a dataset laid out exactly like FGVC-Aircraft.

Input:   <aeroid_2026>/uploads/<image_id>.<ext> and <image_id>.json
             written by the app's contribute portal (src/app, contribute.py).
Output:  <aeroid_2026>/<version>/fgvc-aircraft-2013b/data/
             images/<image_id>.jpg
             images_test.txt                       one image id per line
             images_variant_test.txt               "<image_id> <variant>"
             images_family_test.txt                "<image_id> <family>"
             images_manufacturer_test.txt          "<image_id> <manufacturer>"
             images_box.txt                        "<image_id> xmin ymin xmax ymax"
             variants.txt, families.txt, manufacturers.txt   FGVC's class lists, unchanged
             images_registration_test.txt          "<image_id> <registration>" (not in FGVC)
             variants_2026.txt                     FGVC's variants plus extra_classes.json
             images_variant_2026.txt               "<image_id> <variant>" with the exact type
         <aeroid_2026>/<version>/manifest.csv            every photo, with the extra label fields
         <aeroid_2026>/<version>/DATASET_VERSION.json

The folder is named fgvc-aircraft-2013b because torchvision's FGVCAircraft loader
looks for that name: FGVCAircraft(root=<aeroid_2026>/<version>, split="test") reads it as is.

Rules:
  * Nothing here is training data yet. A photo's split says how it can be used:
      test   an FGVC variant, or a finer type that falls under one (777-300ER is listed
             as 777-300 in the FGVC files), so the current 100-class model can be scored.
      new    a type from extra_classes.json that FGVC has no class for (787-9, A350-900).
      other  typed in by hand as "other".
  * The FGVC-style files hold only the test split, because the loader rejects labels it
    does not know. "new" and "other" photos are still copied, listed in manifest.csv, and
    listed in the registration file when a registration is visible.
  * variants_2026.txt and images_variant_2026.txt carry the exact type of every "test"
    and "new" photo: the label set for a model retrained beyond FGVC's 100 classes.
  * extra_classes.json must stay identical to the copy in src/app.
  * The box is the whole frame until real boxes are annotated.
"""

import csv
import hashlib
import json
import re
import shutil
from pathlib import Path

from PIL import Image

from aeroid_data_pipeline import PIPELINE_VERSION
from aeroid_data_pipeline.common import (
    CLASS_FILES,
    DATASET_NAME,
    LEVELS,
    log,
    utc_now,
    write_json,
)
from aeroid_data_pipeline.preprocess import MANIFEST_COLUMNS

DATASET_2026 = "aeroid_2026"
UPLOADS = "uploads"
OTHER = "other"
SPLIT = "test"
NEW = "new"
EMPTY_SPLITS = ("train", "val", "trainval")  # written empty so tools that list every split still work
COLUMNS_2026 = [*MANIFEST_COLUMNS, "fgvc_variant", "registration", "reg_legible", "other_type",
                 "photographer", "original_filename", "sha256"]
IMAGE_ID = re.compile(r"f[0-9a-f]{8}")
REGISTRATION = re.compile(r"[0-9A-Z+-]{2,10}")


def load_classes() -> dict:
    """FGVC's class lists, the variant -> family / manufacturer mapping, and the extra types.

    Bundled with the package (generated from FGVC's own label files), so converting
    contributed photos does not need the 2.75 GB archive. "extra" maps each type in
    extra_classes.json to (family, manufacturer, FGVC variant it falls under or None)."""
    here = Path(__file__).parent
    data = json.loads((here / "fgvc_classes.json").read_text())
    parents = {row["variant"]: (row["family"], row["manufacturer"]) for row in data["variants"]}
    extra = {}
    for row in json.loads((here / "extra_classes.json").read_text()):
        name, under = row["variant"], row["fgvc_variant"]
        if name in parents or name in extra or name == OTHER:
            raise ValueError(f"extra_classes.json repeats an existing type: {name}")
        if under is not None and parents.get(under) != (row["family"], row["manufacturer"]):
            raise ValueError(f"extra_classes.json: {name} does not match FGVC variant {under!r}")
        extra[name] = (row["family"], row["manufacturer"], under)
    return {"variant": [row["variant"] for row in data["variants"]],
            "family": data["families"], "manufacturer": data["manufacturers"],
            "parents": parents, "extra": extra}


def load_records(uploads: Path, classes: dict) -> list[dict]:
    """Read every label record and fail with the full list of problems, if any."""
    if not uploads.is_dir():
        raise SystemExit(f"no uploads found at {uploads}")
    problems, rows = [], []
    types_by_registration: dict[str, set[str]] = {}
    for path in sorted(uploads.glob("*.json")):
        try:
            record = json.loads(path.read_text())
        except json.JSONDecodeError:
            problems.append(f"{path.name}: not valid JSON")
            continue
        image_id = record.get("image_id", "")
        if not IMAGE_ID.fullmatch(image_id) or path.stem != image_id:
            problems.append(f"{path.name}: image_id {image_id!r} does not match the file name")
            continue
        image = uploads / str(record.get("image", ""))
        if not image.is_file() or image.stem != image_id:
            problems.append(f"{image_id}: image file {record.get('image')!r} is missing")
            continue

        variant = record.get("variant")
        if variant == OTHER:
            if not record.get("other_type"):
                problems.append(f"{image_id}: 'other' needs other_type")
            family = manufacturer = split = OTHER
            fgvc_variant = ""
            kind = f"{OTHER}: {record.get('other_type')}"
        elif variant in classes["parents"]:
            family, manufacturer = classes["parents"][variant]
            fgvc_variant, split, kind = variant, SPLIT, variant
        elif variant in classes["extra"]:
            family, manufacturer, under = classes["extra"][variant]
            fgvc_variant, split, kind = under or "", SPLIT if under else NEW, variant
        else:
            problems.append(f"{image_id}: unknown variant {variant!r}")
            continue

        registration = record.get("registration")
        if registration:
            if not REGISTRATION.fullmatch(registration):
                problems.append(f"{image_id}: malformed registration {registration!r}")
            types_by_registration.setdefault(registration, set()).add(kind)

        rows.append({"image_id": image_id, "split": split, "variant": variant,
                     "fgvc_variant": fgvc_variant, "family": family, "manufacturer": manufacturer,
                     "registration": registration or "",
                     "reg_legible": record.get("reg_legible", ""),
                     "other_type": record.get("other_type") or "",
                     "photographer": record.get("photographer", ""),
                     "original_filename": record.get("original_filename", ""),
                     "sha256": record.get("sha256", ""), "source": image})

    for registration, kinds in sorted(types_by_registration.items()):
        if len(kinds) > 1:
            problems.append(f"{registration} is labelled as different aircraft: {sorted(kinds)}")
    if problems:
        raise SystemExit("label records failed validation:\n  " + "\n  ".join(problems))
    if not rows:
        raise SystemExit(f"no label records found in {uploads}")
    return rows


def _copy_image(source: Path, dest: Path, quality: int) -> tuple[int, int]:
    """Place the photo at dest as a JPEG and return its size. JPEG originals are
    copied byte for byte; PNG and WebP are converted once."""
    with Image.open(source) as image:
        size = image.size
        if dest.is_file() and dest.stat().st_mtime >= source.stat().st_mtime:
            return size
        if image.format == "JPEG":
            shutil.copyfile(source, dest)
        else:
            image.convert("RGB").save(dest, "JPEG", quality=quality)
    return size


def convert_2026(root_dir: Path, version: str = "v1", quality: int = 95) -> dict:
    classes = load_classes()
    rows = load_records(root_dir / UPLOADS, classes)
    out_root = root_dir / version
    out_data = out_root / DATASET_NAME / "data"
    out_images = out_data / "images"
    # A failed run must not leave a completion marker next to partial output.
    (out_root / "DATASET_VERSION.json").unlink(missing_ok=True)
    out_images.mkdir(parents=True, exist_ok=True)

    wanted = {f"{row['image_id']}.jpg" for row in rows}
    for stale in out_images.iterdir():  # a record deleted from uploads/ leaves the dataset too
        if stale.name not in wanted:
            stale.unlink()
    for row in rows:
        width, height = _copy_image(row.pop("source"), out_images / f"{row['image_id']}.jpg", quality)
        # FGVC boxes are 1-based pixel coordinates; the whole frame is (1, 1, width, height).
        row.update(xmin=1, ymin=1, xmax=width, ymax=height,
                   raw_width=width, raw_height=height, width=width, height=height)

    def write_lines(name: str, lines: list[str]) -> None:
        (out_data / name).write_text("".join(f"{line}\n" for line in lines))

    listed = [row for row in rows if row["split"] == SPLIT]
    for level, name in CLASS_FILES.items():
        write_lines(name, classes[level])
    write_lines(f"images_{SPLIT}.txt", [row["image_id"] for row in listed])
    for level in LEVELS:
        # FGVC's files use FGVC's variant names; the exact type is in images_variant_2026.txt.
        column = "fgvc_variant" if level == "variant" else level
        write_lines(f"images_{level}_{SPLIT}.txt", [f"{row['image_id']} {row[column]}" for row in listed])
    typed = [row for row in rows if row["split"] != OTHER]
    write_lines("variants_2026.txt", sorted([*classes["variant"], *classes["extra"]]))
    write_lines("images_variant_2026.txt", [f"{row['image_id']} {row['variant']}" for row in typed])
    for split in EMPTY_SPLITS:
        write_lines(f"images_{split}.txt", [])
        for level in LEVELS:
            write_lines(f"images_{level}_{split}.txt", [])
    write_lines("images_box.txt", [f"{row['image_id']} {row['xmin']} {row['ymin']} "
                                   f"{row['xmax']} {row['ymax']}" for row in rows])
    write_lines(f"images_registration_{SPLIT}.txt",
                [f"{row['image_id']} {row['registration']}" for row in rows if row["registration"]])

    manifest_path = out_root / "manifest.csv"
    with manifest_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS_2026)
        writer.writeheader()
        writer.writerows(rows)
    manifest_sha256 = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    version_record = {
        "dataset": DATASET_2026,
        "version": version,
        "version_id": hashlib.sha256(
            f"{DATASET_2026}|{PIPELINE_VERSION}|{manifest_sha256}".encode()).hexdigest()[:12],
        "pipeline_version": PIPELINE_VERSION,
        "image_count": len(rows),
        "split_counts": {SPLIT: len(listed), NEW: len(typed) - len(listed),
                         OTHER: len(rows) - len(typed)},
        "with_registration": sum(bool(row["registration"]) for row in rows),
        "variants_present": len({row["variant"] for row in typed}),
        "boxes": "whole frame",
        "manifest": manifest_path.name,
        "manifest_sha256": manifest_sha256,
        "created_at": utc_now(),
    }
    write_json(out_root / "DATASET_VERSION.json", version_record)
    log.info("aeroid_2026 dataset %s: %d photos (%d in FGVC classes, %d new types, %d other, "
             "%d with a registration) -> %s",
             version_record["version_id"], len(rows), len(listed), len(typed) - len(listed),
             len(rows) - len(typed),
             version_record["with_registration"], out_root)
    return version_record
