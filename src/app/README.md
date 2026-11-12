# aeroid-app

Web app for AeroID: a FastAPI backend and a simple upload page.

**Live (MS3):** https://aeroid-app-327757858675.us-central1.run.app
(Cloud Run, `us-central1`, project `ac215-aeroid`). Evidence screenshots: [`docs/milestone3/`](../../docs/milestone3/).

### Changes since MS2

| Area | MS2 | MS3 |
|------|-----|-----|
| `/predict` | Stub answer | Trained ViT (`vit-s16-384-box-strong-e30`, 70.9% val) via `model.py`; stub only if no model is configured |
| Model loading | — | Downloads `best.pt`, `classes.json`, `args.json` from GCS at startup (`AEROID_MODEL_URI`) |
| Preprocessing | — | Same `eval_transform` as `src/model` (384 px, resize 439 + center-crop 384) |
| Monitoring | — | One JSON log line per request → Cloud Logging |
| Deployment | Local Docker only | Cloud Build → Artifact Registry → Cloud Run (`cloudbuild.yaml`) |
| Tests | 4 | 11 (real-model path, GCS download, transform, logging, startup) |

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

## Deploy to Cloud Run

Everything runs in project `ac215-aeroid`, region `us-central1` (same region as the data
bucket and Artifact Registry, so the model download at startup is fast and free).

```bash
gcloud config set project ac215-aeroid
```

### One-time setup

The service runs as its own service account that can only **read** the data bucket
(least privilege; no key files are created).

```bash
gcloud iam service-accounts create aeroid-app --display-name="AeroID Cloud Run app"
gcloud storage buckets add-iam-policy-binding gs://ac215-aeroid-data \
  --member="serviceAccount:aeroid-app@ac215-aeroid.iam.gserviceaccount.com" \
  --role="roles/storage.objectViewer"
```

### Build the image (Cloud Build)

From `src/app`. Builds on Google's amd64 machines (no Apple-silicon cross-build needed),
installs CPU-only PyTorch, and pushes to Artifact Registry. `.gcloudignore` keeps `.venv`
and tests out of the upload.

```bash
cd src/app
gcloud builds submit --config cloudbuild.yaml --substitutions _TAG=v1 .
# -> us-central1-docker.pkg.dev/ac215-aeroid/aeroid/app:v1
```

### Deploy

```bash
gcloud run deploy aeroid-app \
  --image=us-central1-docker.pkg.dev/ac215-aeroid/aeroid/app:v1 \
  --region=us-central1 \
  --service-account=aeroid-app@ac215-aeroid.iam.gserviceaccount.com \
  --set-env-vars=AEROID_MODEL_URI=gs://ac215-aeroid-data/runs/vit-s16-384-box-strong-e30,AEROID_MANIFEST_URI=gs://ac215-aeroid-data/processed/manifest.csv \
  --memory=2Gi --cpu=2 --port=8000 \
  --min-instances=0 --max-instances=2 \
  --allow-unauthenticated
```

| Setting | Value | Why |
|---------|-------|-----|
| `--memory / --cpu` | 2 GiB / 2 | PyTorch + ViT-S at 384 px needs ~1 GB; ~0.15 s per image on CPU |
| `--min-instances=0` | scale to zero | No cost when idle; first request after idle waits for a cold start (~15–30 s) |
| `--max-instances=2` | cap | Limits cost |
| `--allow-unauthenticated` | public | Teaching staff can call it without credentials |
| `AEROID_MODEL_URI` | run folder in GCS | Which trained model to serve |

### Redeploy

* **New code:** build with a new tag (`_TAG=v2`), then rerun `gcloud run deploy` with `--image=…/app:v2`.
* **New model, same code:** no rebuild; change only the setting:
  `gcloud run services update aeroid-app --region=us-central1 --update-env-vars=AEROID_MODEL_URI=gs://ac215-aeroid-data/runs/<new-run>`
* Each deploy creates a new **revision** (`aeroid-app-0000N`). If the new model fails to load, the
  revision does not start and the previous one keeps serving. To roll back:
  `gcloud run services update-traffic aeroid-app --region=us-central1 --to-revisions=<old-revision>=100`

## Monitoring

Every request writes one JSON log line to stdout (`log_event` in `api.py`). Cloud Run sends
stdout to **Cloud Logging**, which reads `severity` and stores the other fields as
`jsonPayload.*`, so they can be filtered.

| `message` | Severity | Fields |
|-----------|----------|--------|
| `model_loaded` | INFO | model (run name), load_ms |
| `prediction` | INFO | latency_ms, variant, confidence, is_stub, image_bytes |
| `predict_rejected` | WARNING | status (400/413/415), reason, content_type |
| `predict_failed` | ERROR | error |

**View logs.** Console → *Logs Explorer*, query:

```
resource.type="cloud_run_revision"
resource.labels.service_name="aeroid-app"
jsonPayload.message="prediction"
```

or from a terminal:

```bash
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="aeroid-app" AND jsonPayload.message="prediction"' \
  --limit=5 --format="table(timestamp, jsonPayload.variant, jsonPayload.confidence, jsonPayload.latency_ms)"
```

Use `severity>=WARNING` instead of the `message` line to see only problems. Request counts,
latency and instance counts are on the service's **Metrics** tab in the Cloud Run console.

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
uv sync --group dev
uv run pytest        # 11 tests; no GCP access or real weights needed
```

They cover the response contract, stub fallback, a tiny random-weight ViT run folder
(checks `args.json` is honoured), the 384 px transform, GCS download (mocked), corrupt
and wrong-type uploads, and the structured log lines.

### Known limitation

The ViT is a closed-set classifier: it always picks one of the 100 FGVC variants, even
for a photo of a car (seen in testing: "Cessna 525", 8%). Low confidence is the signal.
Next step: return "not confident" below a threshold chosen on the validation split.

## API

| Method | Path       | Description                              |
|--------|------------|------------------------------------------|
| GET    | `/`        | Upload page                              |
| GET    | `/health`  | Health check → `{"status": "ok", "model": "<run name or stub>"}`|
| POST   | `/predict` | Multipart `file` (JPEG/PNG/WebP, ≤10 MB) |
| GET    | `/docs`    | Interactive API docs (Swagger UI)        |

Errors: `415` not JPEG/PNG/WebP, `400` empty or unreadable image, `413` over 10 MB.

Example requests against the live service:

```bash
URL=https://aeroid-app-327757858675.us-central1.run.app
curl -s $URL/health
# {"status":"ok","model":"vit-s16-384-box-strong-e30"}

curl -s -F "file=@0747566.jpg" $URL/predict | python3 -m json.tool
```

Response (FGVC test image 0747566):

```json
{
  "filename": "0747566.jpg",
  "is_stub": false,
  "vit": {"variant": "707-320", "family": "Boeing 707", "manufacturer": "Boeing", "confidence": 0.7166},
  "ocr": {"registration": null},
  "registry": {"aircraft_type": null, "matches_vit": null},
  "final": {"aircraft_type": "Boeing 707-320",
            "reasoning": "ViT prediction only (72% confidence); OCR, registry and LLM are not connected yet."}
}
```

`ocr` and `registry` are `null` until those steps are connected; with no model configured,
`is_stub` is `true` and the MS2 placeholder answer is returned.

`vit` uses FGVC-Aircraft's three label levels (variant, family, manufacturer).

Note: FGVC images have a 20-pixel copyright banner that the training code crops off.
User uploads don't, so the app does **not** crop it; it only applies the same
resize / center-crop / normalize as `src/model/data.py`.

## Wireframe

See [`docs/app_wireframe.md`](../../docs/app_wireframe.md).
