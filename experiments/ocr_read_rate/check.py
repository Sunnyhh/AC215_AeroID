"""How often can an OCR engine read the registration off our own photos?

For every labelled photo in the aeroid_2026 uploads (gs://ac215-aeroid-data/aeroid_2026/uploads)
this script compares what OCR reads with the registration the contributor typed.

It works in two steps, so the slow part runs only once:

  read   download each photo, run the OCR engine on the whole photo and on overlapping
         tiles, and save every text it found to ocr_<engine>.json. Photos are handled one
         at a time and deleted straight away, so the run needs almost no disk. A photo
         already in the file is skipped, so an interrupted run can simply be started again.
  pick   choose the registration from those saved texts, compare it with the label, and
         write results_<engine>.csv. This takes a second and needs no photos, so the
         picking rules can be changed and re-scored freely.

Run from the repo root (see README.md in this folder):

  uv run --no-project --python 3.11 --with rapidocr --with onnxruntime --with "numpy<2" \
      --with pillow python experiments/ocr_read_rate/check.py read --engine rapidocr
  uv run --no-project --python 3.11 python experiments/ocr_read_rate/check.py pick --engine rapidocr

For EasyOCR use `--with easyocr --with "numpy<2" --with pillow` and `--engine easyocr`.
"""

import argparse
import csv
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src" / "app" / "src"))  # score the app's own code, not a copy

from aeroid_app.ocr import OcrText, RapidOcrReader, pick_registration  # noqa: E402

BUCKET = "gs://ac215-aeroid-data/aeroid_2026/uploads"
COLUMNS = ["image_id", "label", "variant", "width", "height", "picked", "outcome", "found_by",
           "label_in_text", "seconds", "texts"]

TILE = 2048      # tile side in pixels, at the photo's own resolution
OVERLAP = 384    # so a registration cut by one tile edge is whole in the next tile


# ---------- OCR engines: each returns [(text, confidence, text height in px), ...] ----------
def rapidocr_engine():
    reader = RapidOcrReader()  # the same reader the app uses
    return lambda image: [(t.text, t.score, t.height) for t in reader.read_array(image)]


def easyocr_engine():
    import easyocr
    import numpy as np

    reader = easyocr.Reader(["en"], gpu=False)

    def read(image):
        return [(text, float(score), round(float(np.linalg.norm(np.asarray(box[0]) - np.asarray(box[3]))), 1))
                for box, text, score in reader.readtext(image)]

    return read


ENGINES = {"rapidocr": rapidocr_engine, "easyocr": easyocr_engine}


# ---------- Picking: the app's rules (aeroid_app/ocr.py) applied to the saved texts ----------
def pick(texts: list) -> tuple[str | None, str]:
    chosen = pick_registration([OcrText(text, score, height) for text, score, height in texts])
    return (chosen.registration, chosen.how) if chosen else (None, "")


def pick_from_photo(entry: dict) -> tuple[str | None, str]:
    """Whole photo first; only if that gives nothing, the tiles as well.

    The app itself reads the whole photo only (tiling takes about ten times as long), so
    "whole/..." results are what the app achieves and "tiles/..." shows what tiling adds.
    """
    reg, how = pick(entry["whole"])
    if reg:
        return reg, f"whole/{how}"
    reg, how = pick(entry["whole"] + (entry["tiles"] or []))
    return (reg, f"tiles/{how}") if reg else (None, "")


# ---------- Step 1: read ----------
def tiles(image):
    """Overlapping square pieces of the photo at full resolution, for small tail numbers."""
    height, width = image.shape[:2]
    step = TILE - OVERLAP
    for top in range(0, max(height - OVERLAP, 1), step):
        for left in range(0, max(width - OVERLAP, 1), step):
            yield image[top:top + TILE, left:left + TILE]


def load_rgb(path: Path):
    import numpy as np
    from PIL import Image, ImageOps

    with Image.open(path) as photo:
        return np.asarray(ImageOps.exif_transpose(photo).convert("RGB"))


def gcloud(*args: str) -> str:
    return subprocess.run(["gcloud", "storage", *args], check=True, capture_output=True, text=True).stdout


def labelled_photos(tmp: Path) -> list[dict]:
    """The label records that have a legible registration, oldest upload first."""
    gcloud("cp", f"{BUCKET}/*.json", str(tmp))
    records = [json.loads(p.read_text()) for p in sorted(tmp.glob("*.json"))]
    for p in tmp.glob("*.json"):
        p.unlink()
    usable = [r for r in records if r.get("registration") and r.get("reg_legible") == "yes"]
    return sorted(usable, key=lambda r: r["uploaded_at"])


def read_all(engine_name: str, limit: int) -> None:
    store = HERE / f"ocr_{engine_name}.json"
    saved: dict[str, dict] = json.loads(store.read_text()) if store.is_file() else {}
    read = ENGINES[engine_name]()

    def needs_tiles(entry: dict) -> bool:
        """Tiling is slow (about ten times the whole-photo pass), so it is done only for a
        photo whose whole-photo texts give no registration under the current rules."""
        return entry["tiles"] is None and pick(entry["whole"])[0] is None

    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        photos = [r for r in labelled_photos(tmp)
                  if r["image_id"] not in saved or needs_tiles(saved[r["image_id"]])]
        if limit:
            photos = photos[:limit]
        for number, record in enumerate(photos, 1):
            local = tmp / record["image"]
            gcloud("cp", f"{BUCKET}/{record['image']}", str(local))
            image = load_rgb(local)
            local.unlink()  # the photo is never kept
            start = time.perf_counter()
            entry = saved.get(record["image_id"])
            if entry is None:
                whole = read(image)
                entry = saved[record["image_id"]] = {
                    "label": record["registration"], "variant": record.get("variant") or "",
                    "width": image.shape[1], "height": image.shape[0],
                    "whole_seconds": round(time.perf_counter() - start, 2), "tiles_seconds": 0.0,
                    "whole": whole, "tiles": None,  # None = tiling not needed (so far)
                }
            if needs_tiles(entry):
                tile_start = time.perf_counter()
                entry["tiles"] = ([item for tile in tiles(image) for item in read(tile)]
                                  if max(image.shape[:2]) > TILE else [])
                entry["tiles_seconds"] = round(time.perf_counter() - tile_start, 2)
            store.write_text(json.dumps(saved, ensure_ascii=False, indent=1))
            print(f"[{number}/{len(photos)}] {record['image_id']} {len(entry['whole'])} texts whole, "
                  f"tiles {'not needed' if entry['tiles'] is None else len(entry['tiles'])}, "
                  f"{time.perf_counter() - start:.1f}s", flush=True)


# ---------- Step 2: pick and score ----------
def pick_all(engine_name: str) -> None:
    saved: dict[str, dict] = json.loads((HERE / f"ocr_{engine_name}.json").read_text())
    rows = []
    for image_id, entry in saved.items():
        picked, found_by = pick_from_photo(entry)
        label = entry["label"]
        everything = entry["whole"] + (entry["tiles"] or [])
        compact = label.replace("-", "")
        in_text = any(compact in text.upper().replace("-", "").replace(" ", "") for text, _s, _h in everything)
        used_tiles = found_by.startswith("tiles") or not picked
        rows.append({
            "image_id": image_id, "label": label, "variant": entry["variant"],
            "width": entry["width"], "height": entry["height"], "picked": picked or "",
            "outcome": "exact" if picked == label else "wrong" if picked else "none",
            "found_by": found_by, "label_in_text": "yes" if in_text else "no",
            "seconds": f"{entry['whole_seconds'] + (entry['tiles_seconds'] if used_tiles else 0):.1f}",
            "texts": " | ".join(f"{text} ({score:.2f})" for text, score, _h in entry["whole"])[:600],
        })
    results = HERE / f"results_{engine_name}.csv"
    with results.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    total = len(rows)
    count = {o: sum(r["outcome"] == o for r in rows) for o in ("exact", "wrong", "none")}
    print(f"{results.name}: {total} photos")
    for outcome, text in (("exact", "registration read exactly"), ("wrong", "a different registration picked"),
                          ("none", "no registration picked")):
        print(f"  {text:34s} {count[outcome]:4d}  {count[outcome] / total:6.1%}")
    whole = sum(r["outcome"] == "exact" and r["found_by"].startswith("whole") for r in rows)
    print(f"  of which from the whole photo alone (what the app does): {whole}  {whole / total:.1%}")
    by: dict[str, int] = {}
    for r in rows:
        if r["outcome"] == "exact":
            by[r["found_by"]] = by.get(r["found_by"], 0) + 1
    print("  exact reads by method:", dict(sorted(by.items())))
    seen = sum(r["label_in_text"] == "yes" for r in rows if r["outcome"] != "exact")
    print(f"  misses where the OCR did read the label somewhere: {seen}")
    seconds = sorted(float(r["seconds"]) for r in rows)
    print(f"  OCR seconds per photo: median {seconds[len(seconds) // 2]:.1f}, slowest {seconds[-1]:.1f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=["read", "pick"])
    parser.add_argument("--engine", choices=sorted(ENGINES), default="rapidocr")
    parser.add_argument("--limit", type=int, default=0, help="read: only the next N photos (0 = all)")
    args = parser.parse_args()
    if args.step == "read":
        read_all(args.engine, args.limit)
    else:
        pick_all(args.engine)


if __name__ == "__main__":
    main()
