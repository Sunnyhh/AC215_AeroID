# aeroid-app

Web app for AeroID: a FastAPI backend and a simple upload page.

**Status (MS3):** `/predict` runs the **trained ViT** (`src/aeroid_app/model.py`).
OCR, registry lookup and the LLM step are not connected yet, so those fields are `null`.
If no trained model is found, the app falls back to the MS2 **stub** answer (`is_stub: true`).

## Trained model

The app serves one training run from `src/model` (`train.py` writes `args.json`,
`classes.json`, `best.pt`). It reads `args.json` to build the same timm model at the same
`img_size` and to prepare uploads with the same `eval_mode` transform as `data.py`.
Family and manufacturer come from the data pipeline's `manifest.csv`.

| Variable              | Default            | Purpose |
|-----------------------|--------------------|---------|
| `AEROID_MODEL_URI`    | newest `data/runs/*` | Run folder to serve, local path or `gs://` |
| `AEROID_MANIFEST_URI` | `data/processed/manifest.csv` | Label file, local path or `gs://` |
| `AEROID_DATA_DIR`     | `<repo>/data` (`/data` in Docker) | Used when the two above are not set |
| `AEROID_CACHE_DIR`    | `/tmp/aeroid`      | Where `gs://` files are downloaded |

Served in MS3: `gs://ac215-aeroid-data/runs/vit-s16-384-box-strong-e30`
(ViT-S/16 at 384 px, 70.9% val mean per-class accuracy).

Note: that run was trained on images cropped to the aircraft's bounding box. Uploads have
no box, so the app only center-crops; photos where the aircraft fills the frame work best.

## Monitoring

Every request writes one JSON log line to stdout (`log_event` in `api.py`): `model_loaded`
at startup, `prediction` (latency_ms, variant, confidence, is_stub), `predict_rejected`
(WARNING) and `predict_failed` (ERROR). On Cloud Run these appear in Cloud Logging with
their severity, and each field can be filtered, e.g. `jsonPayload.message="prediction"`.

## Run locally

```bash
cd src/app
uv sync
uv run aeroid-app        # http://localhost:8000
```

## Run with Docker

From the repository root (uses `docker-compose.yml`):

```bash
make app
```

Or build just this container:

```bash
cd src/app
docker build -t aeroid/app .
docker run --rm -p 8000:8000 -v "$(pwd)/../../data:/data" aeroid/app
```

Open http://localhost:8000, choose an aircraft photo, click **Identify aircraft**.

## Tests

```bash
uv run pytest
```

## API

| Method | Path       | Description                              |
|--------|------------|------------------------------------------|
| GET    | `/`        | Upload page                              |
| GET    | `/health`  | Health check → `{"status": "ok", "model": "<run name or stub>"}`|
| POST   | `/predict` | Multipart `file` (JPEG/PNG/WebP, ≤10 MB) |
| GET    | `/docs`    | Interactive API docs (Swagger UI)        |

Example `/predict` response (stub mode; with the real model `is_stub` is `false`
and `ocr`/`registry` are `null` for now):

```json
{
  "filename": "plane.jpg",
  "is_stub": true,
  "vit": {"variant": "737-800", "family": "Boeing 737", "manufacturer": "Boeing", "confidence": 0.87},
  "ocr": {"registration": "N12345"},
  "registry": {"aircraft_type": "Boeing 737-800", "matches_vit": true},
  "final": {"aircraft_type": "Boeing 737-800", "reasoning": "..."}
}
```

`ocr.registration` and `registry.aircraft_type` are `null` when the registration
isn't readable or isn't in the registry; the ViT always answers.
`vit` uses FGVC-Aircraft's three label levels (variant, family, manufacturer).

Note: FGVC images have a 20-pixel copyright banner that the training code crops off.
User uploads don't, so the app does **not** crop it; it only applies the same
resize / center-crop / normalize as `src/model/data.py`.

## Wireframe

See [`docs/app_wireframe.md`](../../docs/app_wireframe.md).
