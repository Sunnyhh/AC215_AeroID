"""Stage 2: validate annotations, crop and resize images, and version the result.

Inputs:  data/raw/fgvc-aircraft-2013b/   (from the ingest stage)
Outputs: data/processed/fgvc-aircraft-2013b/data/{images/*.jpg, *.txt}
             same layout as the raw set, so torchvision.datasets.FGVCAircraft can
             read it with root=data/processed; images have the 20px copyright
             banner removed and are resized so the shortest side is 320px.
         data/processed/manifest.csv       one row per image with split, labels,
             raw bounding box, raw and processed dimensions.
         data/processed/DATASET_VERSION.json  a content-derived version id that
             downstream containers record so every model run names its data.
"""

import csv
import hashlib
import json
import shutil
from multiprocessing import Pool
from pathlib import Path

from PIL import Image

from aeroid_data_pipeline import PIPELINE_VERSION
from aeroid_data_pipeline.common import (
    BANNER_HEIGHT,
    CLASS_FILES,
    DATASET_NAME,
    EXPECTED_IMAGES,
    LEVELS,
    SPLITS,
    log,
    read_json,
    utc_now,
    write_json,
)

MANIFEST_COLUMNS = ["image_id", "split", "variant", "family", "manufacturer",
                    "xmin", "ymin", "xmax", "ymax",
                    "raw_width", "raw_height", "width", "height"]


def _read_lines(path: Path) -> list[str]:
    return [line for line in path.read_text().splitlines() if line.strip()]


def load_annotations(data_path: Path) -> list[dict]:
    """Join split membership, the three label levels and boxes; fail on inconsistency."""
    problems = []
    rows: dict[str, dict] = {}
    classes = {level: set(_read_lines(data_path / name)) for level, name in CLASS_FILES.items()}

    for split in SPLITS:
        ids = _read_lines(data_path / f"images_{split}.txt")
        if len(ids) != len(set(ids)):
            problems.append(f"duplicate ids in images_{split}.txt")
        for image_id in ids:
            if image_id in rows:
                problems.append(f"{image_id} appears in both {rows[image_id]['split']} and {split}")
            rows[image_id] = {"image_id": image_id, "split": split}
        for level in LEVELS:
            labelled = {}
            for line in _read_lines(data_path / f"images_{level}_{split}.txt"):
                image_id, label = line.split(maxsplit=1)
                labelled[image_id] = label
                if label not in classes[level]:
                    problems.append(f"unknown {level} '{label}' for {image_id}")
            if set(labelled) != set(ids):
                problems.append(f"images_{level}_{split}.txt ids differ from images_{split}.txt")
            for image_id, label in labelled.items():
                if image_id in rows:
                    rows[image_id][level] = label

    boxed = set()
    for line in _read_lines(data_path / "images_box.txt"):
        image_id, *coords = line.split()
        boxed.add(image_id)
        if image_id in rows:
            rows[image_id].update(zip(("xmin", "ymin", "xmax", "ymax"), map(int, coords)))
    if boxed != set(rows):
        problems.append("images_box.txt does not cover exactly the annotated images")

    missing = [i for i in rows if not (data_path / "images" / f"{i}.jpg").is_file()]
    if missing:
        problems.append(f"{len(missing)} image files missing, e.g. {missing[:3]}")
    if len(rows) != EXPECTED_IMAGES:
        problems.append(f"expected {EXPECTED_IMAGES} annotated images, found {len(rows)}")

    if problems:
        raise SystemExit("annotation validation failed:\n  " + "\n  ".join(problems[:20]))
    log.info("annotations OK: %d images, %d variants, %d families, %d manufacturers",
             len(rows), len(classes["variant"]), len(classes["family"]),
             len(classes["manufacturer"]))
    return [rows[i] for i in sorted(rows)]


def _process_one(task: tuple[str, str, str, int, int, bool]) -> tuple[str, int, int, int, int]:
    """Crop the banner, downscale so the shortest side is `shortest_side`, save as JPEG."""
    image_id, src, dst, shortest_side, quality, force = task
    src, dst = Path(src), Path(dst)
    with Image.open(src) as image:
        raw_width, raw_height = image.size
        if dst.is_file() and not force:
            with Image.open(dst) as done:
                return image_id, raw_width, raw_height, done.width, done.height
        image = image.convert("RGB").crop((0, 0, raw_width, raw_height - BANNER_HEIGHT))
        scale = min(1.0, shortest_side / min(image.size))
        if scale < 1.0:
            image = image.resize((round(image.width * scale), round(image.height * scale)),
                                 Image.Resampling.LANCZOS)
        image.save(dst, "JPEG", quality=quality)
        return image_id, raw_width, raw_height, image.width, image.height


def preprocess(data_dir: Path, shortest_side: int = 320, quality: int = 90,
               workers: int | None = None, force: bool = False) -> dict:
    raw_data = data_dir / "raw" / DATASET_NAME / "data"
    processed_dir = data_dir / "processed"
    out_data = processed_dir / DATASET_NAME / "data"
    out_images = out_data / "images"
    if not raw_data.is_dir():
        raise SystemExit(f"raw dataset not found at {raw_data}; run the ingest stage first")

    ingest_record = read_json(data_dir / "raw" / "INGEST.json") or {}
    params = {"banner_height": BANNER_HEIGHT, "shortest_side": shortest_side,
              "jpeg_quality": quality, "pipeline_version": PIPELINE_VERSION}

    previous = read_json(processed_dir / "DATASET_VERSION.json") or {}
    # Cached JPEGs are valid only for the configuration that produced them.
    # A missing marker also covers an interrupted preprocessing run.
    force = force or previous.get("preprocessing") != params or (
        previous.get("raw_archive_md5") != ingest_record.get("archive_md5"))

    rows = load_annotations(raw_data)
    # An interrupted run must not leave a successful marker next to partial JPEGs.
    (processed_dir / "DATASET_VERSION.json").unlink(missing_ok=True)
    out_images.mkdir(parents=True, exist_ok=True)
    for txt in raw_data.glob("*.txt"):
        shutil.copyfile(txt, out_data / txt.name)

    tasks = [(r["image_id"], str(raw_data / "images" / f"{r['image_id']}.jpg"),
              str(out_images / f"{r['image_id']}.jpg"), shortest_side, quality, force)
             for r in rows]
    log.info("processing %d images with %s workers -> %s", len(tasks), workers or "all", out_images)
    dims = {}
    with Pool(workers) as pool:
        for n, (image_id, rw, rh, w, h) in enumerate(
                pool.imap_unordered(_process_one, tasks, chunksize=64), start=1):
            dims[image_id] = (rw, rh, w, h)
            if n % 2000 == 0 or n == len(tasks):
                log.info("  %d / %d images", n, len(tasks))

    manifest_path = processed_dir / "manifest.csv"
    with manifest_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        for row in rows:
            rw, rh, w, h = dims[row["image_id"]]
            writer.writerow({**row, "raw_width": rw, "raw_height": rh, "width": w, "height": h})
    manifest_sha256 = hashlib.sha256(manifest_path.read_bytes()).hexdigest()

    archive_md5 = ingest_record.get("archive_md5") or "unverified"
    version_id = hashlib.sha256(
        f"{DATASET_NAME}|{archive_md5}|{json.dumps(params, sort_keys=True)}|{manifest_sha256}"
        .encode()).hexdigest()[:12]
    version = {
        "dataset": DATASET_NAME,
        "version_id": version_id,
        "raw_archive_md5": ingest_record.get("archive_md5"),
        "raw_archive_verified": bool(ingest_record.get("archive_verified")),
        "preprocessing": params,
        "image_count": len(rows),
        "split_counts": {s: sum(r["split"] == s for r in rows) for s in SPLITS},
        "manifest": manifest_path.name,
        "manifest_sha256": manifest_sha256,
        "created_at": utc_now(),
    }
    write_json(processed_dir / "DATASET_VERSION.json", version)
    log.info("wrote %s and %s (dataset version %s)", manifest_path.name,
             "DATASET_VERSION.json", version_id)
    return version
