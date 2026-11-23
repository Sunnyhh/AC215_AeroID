# OCR read rate on our own photos

How often can OCR read an aircraft's registration off a photo? Measured on the 150 labelled
photos in `aeroid_2026` (uploaded 21-22 November 2026) whose registration the contributor
marked as legible. The engine is [RapidOCR](https://github.com/RapidAI/RapidOCR) 3.10
(PaddleOCR models on ONNX Runtime, CPU only, no API key and no per-call cost).

## Result

The app reads the whole photo once and applies the picking rules in
`src/app/src/aeroid_app/ocr.py`:

| Outcome | Photos | Share |
|---|---|---|
| Registration read exactly | 121 | 80.7% |
| No registration picked (the app then answers from the photo alone) | 26 | 17.3% |
| A wrong registration picked | 3 | 2.0% |

- **Speed:** about 0.8 s per photo on an M2 laptop (slowest 1.1 s).
- **With tiling** (the photo is also read in overlapping 2048 px tiles when the whole-photo
  pass finds nothing): 129 exact (86.0%), 8 wrong, 13 none. Tiling takes roughly ten times
  as long and adds wrong picks, so the app does not use it.

**The 80.7% is an underestimate of the engine.** Some of these registrations are not
actually readable in the photo: the contributor looked them up before typing the label.
Those photos are still marked `reg_legible: yes` and are counted as misses here.

## What the picking rules do

OCR returns every text in the photo: the airline name, slogans, "BOEING 787-9", container
numbers. The rules choose the registration among them.

- **Plain words are never candidates.** The first version turned "DELTA" into `D-ELTA`
  (a real aircraft in the registry) and "HAINAN" into `HA-INAN`. It picked a wrong
  registration in 26 of the 150 photos; the current rules do so in 3.
- **The registry confirms a read.** A candidate that is a known airframe is preferred.
- **Look-alike misreads are corrected:** `9K-A0C` to 9K-AOC, `B-30ID` to B-301D, `N363GT`
  to N863GT, but only when exactly one known airframe fits.
- **No pick is better than a wrong pick.** A wrong registration would make the registry
  name the wrong aircraft with confidence.

## The remaining misses

- **Partly hidden or cut off:** only `B-15`, `04U` or `WBE` is visible or readable.
- **Small in the frame:** found only by tiling.
- **Another aircraft's registration:** a background aircraft is read (`B-6453` for B-30CE).
- **Misreads too far from the truth:** `HIL7837` for HL7637.

## Resolution cannot be traded for speed

On Cloud Run (2 CPUs) the OCR takes about 8 s for a 7 MB photo, so shrinking the photo was
tested on 40 of the 150 photos (every fourth one), with two threads on an M2 laptop:

| Setting | Read exactly | Nothing picked | Seconds per photo |
|---|---|---|---|
| Default: text detection on a 2000 px image | 31 | 6 | 1.19 |
| Text detection on a 1280 px image | 22 | 15 | 0.54 |
| Text detection on a 960 px image | 9 | 28 | 0.32 |
| Whole photo shrunk to 1280 px | 15 | 21 | 0.54 |

Registrations are small, so the read rate collapses with resolution. The app keeps the
default and gets its speed from elsewhere: decoding large JPEGs at reduced size, and more
CPU for the service.

## Caveats

- **The rules were adjusted on these same 150 photos,** so the numbers are optimistic for
  new photos. A fresh batch of contributed photos would be the fair re-test.
- **The photos are skewed:** 787-9 and A350-900 are almost half of them, and most are
  side-on shots in good light.
- **EasyOCR was not run.** The script supports it (`--engine easyocr`) for a later comparison.
- **One label looks wrong:** the test upload `f48d82456` is labelled N773AN (a 777-200), but
  the photo shows N719AN, a 777-300ER. It is not among the 150, which are the uploads from
  the bucket; it is the single local test photo.

## Files

| File | What it is |
|---|---|
| `check.py` | The script. `read` runs the OCR and saves every text; `pick` applies the app's rules and scores them. |
| `ocr_rapidocr.json` | Every text RapidOCR found in each photo (whole photo, and tiles where they were needed). |
| `results_rapidocr.csv` | One row per photo: label, picked registration, outcome. Includes the tiling pass. |

## Re-running

From the repo root. Photos are downloaded one at a time and never kept; `read` skips photos
already in `ocr_rapidocr.json`, so delete that file to start over.

```bash
uv run --no-project --python 3.11 --with rapidocr --with onnxruntime --with "numpy<2" \
    --with pillow python experiments/ocr_read_rate/check.py read --engine rapidocr
uv run --no-project --python 3.11 python experiments/ocr_read_rate/check.py pick --engine rapidocr
```

`pick` needs no photos and takes a second, so a change to the rules in `ocr.py` can be
re-scored straight away. It prints the totals with tiling; the whole-photo-only figures in
the table above are the rows whose `found_by` starts with `whole`.
