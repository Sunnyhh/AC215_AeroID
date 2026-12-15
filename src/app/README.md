# aeroid-app

Backend FastAPI service for AeroID: serves the modular aircraft identification pipeline, aircraft
coverage catalog, and `aeroid_2026` contribution API. The user-facing React UI lives in its own
container under [`src/frontend/`](../frontend/README.md).

**Live (MS3):** https://aeroid-app-327757858675.us-central1.run.app
(Cloud Run, `us-central1`, project `ac215-aeroid`). Evidence screenshots: [`docs/milestone3/`](../../docs/milestone3/).  
**Design Doc (MS4):** [`docs/milestone4/DESIGN.md`](../../docs/milestone4/DESIGN.md).

### Changes across milestones

| Area | MS2 | MS3 | MS4 |
|------|-----|-----|-----|
| `/predict` | Stub answer | Trained ViT (`vit-s16-384-box-strong-e30`, 70.9% val) | Modular 5-stage `AeroIdPipeline` (`pipeline/`): singleton cached in FastAPI `lifespan`, `asyncio.to_thread` non-blocking inference, concurrent ViT ‖ OCR execution, server-side `crop_x/y/w/h` (original pixels preserved for OCR), Top-K + family rollup, self-contained `FinalResult` (3 answer shapes: `variant` / `family` / `uncertain`), backend subcode resolver (`taxonomy.resolve_aircraft_type`), fault isolation |
| Frontend | Static HTML in `src/app/static/` | Static HTML (`index.html`, `contribute.html`) | Retired `static/` and `GET /contribute` HTML; pure JSON API with CORS + Nginx proxy from dedicated `src/frontend/` container |
| Catalog & Feedback | — | — | Public `GET /catalog` (197 taxonomy types with active-model coverage) and public `POST /feedback` (`request_id`-linked JSONL verdict log) |
| Model loading | — | Downloads `best.pt`, `classes.json`, `args.json` from GCS at startup | Same + bundled `taxonomy.json` fallback if `manifest.csv` is absent |
| Monitoring | — | One JSON log line per request → Cloud Logging | Adds `request_id`, `family_confidence`, `answer_kind`, `is_low_confidence`, `crop_applied`, feedback logs, and per-stage error warnings |
| Tests & Lint | 4 | 11 | 81 pytest tests (API v2 contract, `model_view_box`, real ViT attention rollout, `DemoRegistryStage` (`stub` / `is_demo`), conflict reconciliation, stage protocols, parallel ViT‖OCR, server-side crop, subcode mapping, feedback, fault isolation, contribute) + `ruff check` |

**Status (MS4):** `/predict` runs the **trained ViT** through the singleton `AeroIdPipeline` (`src/aeroid_app/pipeline/`).
OCR, registry lookup, router, and LLM synthesis are wired behind unified `PipelineContext` `Protocol` interfaces and
selected once at startup via `AEROID_*_PROVIDER` environment variables (defaulting to `status: "not_configured"` until
connected; registry automatically marks `status: "skipped"` when OCR reads no registration). If no trained model is
found, `/predict` falls back to **stub** mode (`is_stub: true`).

## Trained model

The app serves one training run from `src/model` (`train.py` writes `args.json`,
`classes.json`, `best.pt`). It reads `args.json` to build the same timm model at the same
`img_size` and to prepare uploads with the same `eval_mode` transform as `data.py`.
Family and manufacturer come from the data pipeline's `manifest.csv` (falling back to the bundled
`taxonomy.json` when running without a local manifest).

| Variable | Default | Purpose |
|---|---|---|
| `AEROID_MODEL_URI` | newest `data/runs/*` | Run folder to serve, local path or `gs://` |
| `AEROID_MANIFEST_URI` | `data/processed/manifest.csv` | Label file, local path or `gs://` |
| `AEROID_DATA_DIR` | `<repo>/data` (`/data` in Docker) | Used when the two above are not set |
| `AEROID_CACHE_DIR` | `/tmp/aeroid` | Where `gs://` files are downloaded |
| `AEROID_LOW_CONFIDENCE_THRESHOLD` | `0.35` | Top-1 softmax cutoff below which `vit.is_low_confidence` triggers |
| `AEROID_FAMILY_CONFIDENCE_THRESHOLD` | `0.50` | Rolled-up family confidence cutoff for reporting a family-level answer |
| `AEROID_HIGH_CONFIDENCE_THRESHOLD` | `0.65` | Top-1 cutoff for reporting a specific variant without registry confirmation |
| `AEROID_OCR_PROVIDER` / `AEROID_REGISTRY_PROVIDER` / `AEROID_LLM_PROVIDER` | `none` | Optional stage provider slots resolved once in `get_pipeline()` |
| `AEROID_FEEDBACK_PATH` | `<data dir>/feedback/feedback.jsonl` | JSONL path for `POST /feedback` verdicts |
| `AEROID_CORS_ORIGINS` | `http://localhost:3000,…` | Comma-separated allowed browser origins for local dev |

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

The service runs as its own service account (no key files are created). It reads the model
and manifest from the data bucket, and the contribute portal writes uploads to it.

```bash
gcloud iam service-accounts create aeroid-app --display-name="AeroID Cloud Run app"
gcloud storage buckets add-iam-policy-binding gs://ac215-aeroid-data \
  --member="serviceAccount:aeroid-app@ac215-aeroid.iam.gserviceaccount.com" \
  --role="roles/storage.objectViewer"
# Contribute portal: create and overwrite objects (a re-upload replaces the label record).
gcloud storage buckets add-iam-policy-binding gs://ac215-aeroid-data \
  --member="serviceAccount:aeroid-app@ac215-aeroid.iam.gserviceaccount.com" \
  --role="roles/storage.objectUser"
```

`objectUser` covers the whole bucket; the portal code only writes under `aeroid_2026/`.

### Build the image (Cloud Build)

From `src/app`. Builds on Google's amd64 machines (no Apple-silicon cross-build needed),
installs CPU-only PyTorch, and pushes to Artifact Registry. `.gcloudignore` keeps `.venv`
and tests out of the upload.

```bash
cd src/app
gcloud builds submit --config cloudbuild.yaml --substitutions _TAG=v3 .
# -> us-central1-docker.pkg.dev/ac215-aeroid/aeroid/app:v3
```

Deployed tags: `v1` (MS3), `v2` (contribute portal), `v3` (portal with the extra aircraft types).

### Deploy

```bash
gcloud run deploy aeroid-app \
  --image=us-central1-docker.pkg.dev/ac215-aeroid/aeroid/app:v3 \
  --region=us-central1 \
  --service-account=aeroid-app@ac215-aeroid.iam.gserviceaccount.com \
  --set-env-vars=AEROID_MODEL_URI=gs://ac215-aeroid-data/runs/vit-s16-384-box-strong-e30,AEROID_MANIFEST_URI=gs://ac215-aeroid-data/processed/manifest.csv,AEROID_2026_URI=gs://ac215-aeroid-data/aeroid_2026 \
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
| `AEROID_2026_URI` | folder in GCS | Where the contribute portal stores uploads and the contributor list |

### Redeploy

* **New code:** build with a new tag (`_TAG=v4`), wait for `STATUS: SUCCESS`, then
  `gcloud run deploy aeroid-app --image=…/app:v4 --region=us-central1`. Settings carry over
  from the last revision, so only the image needs to be given.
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

## Contribute portal

`/contribute` collects the team's own aircraft photos, with labels, for the AeroID 2026 dataset.
It is not linked from the main page; share the address with contributors directly.
After signing in, drop any number of photos; each becomes a row with a thumbnail, a
registration box and an aircraft-type search box.

- **Sign-in** is one shared passcode for the group plus a fixed list of names. A contributor
  enters the passcode and picks their name; nobody types a name, so every upload by one
  person carries the same spelling. This suits a small group that trusts each other: the
  passcode keeps strangers out, but it does not prove which contributor is uploading.
  "Remember me on this device" keeps both in the browser so they are entered once.
  The names and a salted scrypt hash of the passcode are in `contributors.json` in the
  upload store; the passcode itself is never stored.

  ```bash
  make contribute-passcode                 # set a new random passcode, printed once
  make contribute-passcode ARGS=--choose   # or type your own
  make contributor NAME="Sunny Li"         # put a name on the list
  cd src/app && uv run aeroid-contributors add "Allen Xu" "Jeff Dai"   # or several at once
  cd src/app && uv run aeroid-contributors list
  cd src/app && uv run aeroid-contributors remove sunny
  ```

  The commands act on wherever `AEROID_2026_URI` points, so prefix them with
  `AEROID_2026_URI=gs://ac215-aeroid-data/aeroid_2026` to manage the deployed list.
- **Aircraft type** is searched by typing but can only be saved as a listed type, or
  "Other / not listed" with the type typed out. The list is the 100 FGVC-Aircraft variants
  plus the types in [`extra_classes.json`](src/aeroid_app/extra_classes.json), which FGVC
  (2013) does not have: newer airliners (787, A350, A220, 737 MAX, A320neo family, A330neo,
  747-8I, E175, E190-E2, Dash 8-400, C919 and others) and finer variants (777-200ER,
  777-200LR, 777-300ER, 767-300ER, 737-900ER, freighters such as 777F and 767-300F,
  ATR 72-600, MD-82). Names are the manufacturer's variant names, as Planespotters writes
  them; airline customer codes (777-367ER) and engine codes (A350-941) are never stored.
  Business jets, military and light aircraft outside FGVC go under "Other".
  Each extra type names the FGVC class it falls under (`fgvc_variant`, such as 777-300 for
  777-300ER) or `null` when FGVC has none. To add a type, add it to that file and to the
  identical copy in `src/data_pipeline/src/aeroid_data_pipeline/`. `A333`, `330-300` and
  `A330-343` all find *Airbus A330-300*. The extra search names are in
  [`aliases.json`](src/aeroid_app/aliases.json) and can be edited freely.
- **Registration** is stored in one form: `g eupt` and `GEUPT` become `G-EUPT`, `n123ab`
  becomes `N123AB`. The rules and the country prefix table are in
  [`registration.py`](src/aeroid_app/registration.py). An unknown pattern is saved with a warning.
- **The type is filled in from the registration** when the aircraft database knows it. An
  earlier upload of the same registration comes first; a type the contributor already
  picked is never replaced, only questioned. Some ICAO type codes cover several of our
  types (B772 is both 777-200 and 777-200ER); the type is then filled in only when the
  database's model text says which one, and otherwise the search box offers just those
  types. The database is a snapshot with some wrong rows, so the page asks the contributor
  to check the photo. The lookup is [`registration_types.py`](src/aeroid_app/registration_types.py),
  and it is meant to serve the OCR result on the main page later.
  `registration_types.json` (about 120,000 registrations) is generated, not edited. To
  refresh it, download a newer `aircraft-database-complete-YYYY-MM.csv` from
  <https://opensky-network.org/datasets/metadata/> and run
  `uv run python scripts/build_registration_types.py <that csv>`.
  Data: [The OpenSky Network](https://opensky-network.org) aircraft database, provided as
  is. Matthias Schäfer, Martin Strohmeier, Vincent Lenders, Ivan Martinovic and Matthias
  Wilhelm. "Bringing Up OpenSky: A Large-scale ADS-B Sensor Network for Research". In
  *Proceedings of the 13th IEEE/ACM International Symposium on Information Processing in
  Sensor Networks (IPSN)*, pages 83-94, April 2014.
- **Each photo** is stored untouched as `uploads/<image_id>.<ext>` next to
  `uploads/<image_id>.json`. The id is `f` plus the first 8 hex digits of the file's SHA-256,
  so uploading the same photo again updates its label instead of adding a copy.

| Setting | Default | Meaning |
|---|---|---|
| `AEROID_2026_URI` | `<data dir>/aeroid_2026` | Where uploads and `contributors.json` are stored: a local folder or `gs://bucket/prefix` |

| Method | Path | Description |
|---|---|---|
| GET | `/contribute/config` | Aircraft types for the search box, upload limit |
| GET | `/contribute/registration?value=` | A typed registration in its stored form, and its aircraft type(s) from the aircraft database |
| GET | `/contribute/names` | The contributor names to pick from |
| GET | `/contribute/registrations` | Registrations saved so far and their aircraft type |
| POST | `/contribute` | One photo (JPEG, PNG or WebP, up to 30 MB) and its labels; `gallery=true` also shows it in the public Gallery |
| GET | `/gallery`, `/gallery/photos/{image_id}` | The photos chosen for the Gallery (public) |

*(The Contribute UI is served at `/contribute` by the React container on `:3000`.)*

The last three need the shared passcode in the `X-Contribute-Passcode` header; the upload also
needs `X-Contribute-Name`, which must be a name on the list.

Turn the uploads into FGVC-style label files with `make convert-2026`
(see the [data pipeline README](../data_pipeline/README.md#aeroid-2026-dataset)).

## Run locally

```bash
cd src/app
uv sync
uv run aeroid-app        # http://localhost:8000
```

## Run with Docker

From the repository root (starts both the React frontend on `:3000` and this API on `:8000`):

```bash
docker compose up --build    # or: make up
```

Or build just this API container:

```bash
cd src/app
docker build -t aeroid/app .
docker run --rm -p 8000:8000 -v "$(pwd)/../../data:/data" aeroid/app
```

Open http://localhost:3000 for the web application or http://localhost:8000/docs for Swagger UI.

## Tests & Linting

```bash
uv sync --group dev
uv run pytest                  # 81 tests; no GCP access or real weights needed
uv run ruff check src tests    # linting
```

They cover the v2 response contract, top-K & family rollup, 3-shape `FinalResult` synthesis &
registry override consistency, backend subcode normalization (`A320-214 → A320`, `737-8AS → 737-800`),
server-side crop coordinates, parallel ViT ‖ OCR execution, `skipped` registry behavior, `POST /feedback`,
fault isolation, `/catalog`, stub fallback, a tiny random-weight ViT run folder, the 384 px transform,
GCS download (mocked), corrupt/wrong-type uploads, structured logs, and all `/contribute/*` endpoints.

### Answer shapes & closed-set handling

The ViT is a closed-set classifier over 100 FGVC variants (so a photo of a car previously yielded
`"Cessna 525"` at 8%). In MS4, `FinalResult` explicitly chooses among three honest shapes based on
evidence:
- `variant`: specific variant when top-1 ≥ `0.65` (or corroborated/overridden by registry).
- `family`: family-level answer when rolled-up family probability ≥ `0.50` while fuselage-length siblings compete (e.g., *Airbus A320 family — Closest visual match is A318; could also be A319 or A320*).
- `uncertain`: below thresholds (`final.is_uncertain: true`), prompting the user to crop closer or check whether the aircraft is a newer post-2013 type outside the 100-class catalog.

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Service discovery metadata (`service`, `version`, `docs`, `health`, `catalog`, `feedback`) |
| GET | `/health` | Readiness, loaded model metadata, thresholds, and per-stage status map (`vit`, `ocr`, `registry`, `router`, `synthesis`) |
| GET | `/catalog` | Public aircraft coverage catalog (`100` in-model FGVC variants + `97` upcoming `aeroid_2026` classes) |
| POST | `/predict` | Multipart original `file` (JPEG/PNG/WebP, ≤10 MB) + optional `?top_k=5`, `crop_x/crop_y/crop_w/crop_h`, and `registration` → `PredictResponse` v2 |
| POST | `/feedback` | Public result feedback (`request_id`, `verdict`, optional `correct_variant` / `note`) → JSONL log |
| GET | `/docs` | Interactive API docs (Swagger UI) |

Errors: `415` not JPEG/PNG/WebP, `400` empty or unreadable image, `413` over 10 MB, `422` invalid parameters.

Example requests locally:

```bash
URL=http://localhost:8000
curl -s $URL/health | python3 -m json.tool
curl -s -F "file=@photo.jpg" "$URL/predict?top_k=5" | python3 -m json.tool
```

See [`docs/milestone4/DESIGN.md`](../../docs/milestone4/DESIGN.md#6-api-contract-summary--pluggable-pipeline-protocol) for the
complete v2 JSON payload schema and stage plug-in instructions.
