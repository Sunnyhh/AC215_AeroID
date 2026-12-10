# AeroID
> **Harvard AC 215**: Tool-Augmented Aircraft Identification  
> **Team #100**: Allen Xu, Jeff Dai, Saurabh Saugar, Sunny Li

AeroID identifies aircraft variants (for example *Boeing 737-800* vs *737-900*) from photographs.
A containerised pipeline ingests, preprocesses and versions the FGVC-Aircraft dataset and fine-tunes a
pretrained Vision Transformer on Vertex AI with W&B tracking. In **Milestone 4**, AeroID adds a
dedicated containerized React frontend (`src/frontend`), an upgraded contract-first modular FastAPI
inference pipeline (`src/app/pipeline`), and a complete Application Design Document:

- **Application Design Document (MS4):** [`AeroID_Application_Design_Document.pdf`](docs/milestone4/AeroID_Application_Design_Document.pdf) ([Markdown version](docs/milestone4/DESIGN.md))
- **Local App (single command):** `docker compose up --build` → Frontend at http://localhost:3000 · API at http://localhost:8000 (Swagger at `/docs`)
- **Live Cloud Run (MS3):** https://aeroid-app-327757858675.us-central1.run.app
- **Best model:** `vit-s16-384-box-strong-e30`, 70.9% validation mean per-class accuracy over 100 variants

## Quick Start (Milestone 4 — Single Command)

Start the full user-facing application (React/Nginx frontend on `:3000` + FastAPI backend on `:8000`)
with zero manual configuration:

```bash
git clone git@github.com:sunnyhh/AC215_AeroID.git
cd AC215_AeroID
git switch milestone4
docker compose up --build   # or: make up
```

- **Frontend:** http://localhost:3000 (`/` photo-first Identify UI, `/contribute` field dataset uploader, Supported aircraft, History & Technical details drawers)
- **Backend API:** http://localhost:8000 (`/health`, `/catalog`, `/predict`, `/feedback`, `/docs`)

If trained weights exist under `data/runs/<run>/` (or `AEROID_MODEL_URI` is set in `.env`; see
[`.env.example`](.env.example)), the backend serves live ViT inference automatically. On a fresh clone
without weights, the stack starts cleanly in **Stub Mode** with a single-line notice so every screen
and flow can be tested immediately.

## Milestone 4 Highlights (Objectives 1 & 2)

| Area | What changed since MS3 | Where |
|---|---|---|
| **Application Design Document** | Solution & technical architecture, data flow & sequence diagrams, UI evolution, API v2 contract, code organization, and known limitations (Markdown + PDF) | [`docs/milestone4/DESIGN.md`](docs/milestone4/DESIGN.md), [`AeroID_Application_Design_Document.pdf`](docs/milestone4/AeroID_Application_Design_Document.pdf) |
| **Dedicated Frontend Container** | React 19 + Vite + TypeScript + Tailwind CSS v4 (self-hosted IBM Plex Sans/Mono, archival paper & aviation navy palette, zero CDN dependencies), served via Nginx on `:3000` proxying `/api/*` → `app:8000`. Features auto-run uploads, a **3-outcome CC0 sample tour** (*Exact match*, *Family only*, *Outside the model*), a locked 1:1 square adjustable frame on the photo (undimmed on confident answers; optional `Focus map`), deduplicated `Manufacturer / Family / Variant` depth meter with source attribution, to-scale fuselage bars under the photo, one unified `Confirm` list, above-the-fold registration box backed by clearly labelled demo records + conflict state, **Aircraft Profile** drawers, toggleable **Details** drawer, migrated `/contribute`, Catalog, and History | [`src/frontend/`](src/frontend/README.md) |
| **Modular Pluggable Pipeline** | Refactored `/predict` into a lifespan-cached 5-stage `AeroIdPipeline` (`Vision`, `OCR`, `Registry`, `Router`, `Synthesis`) using a unified `PipelineContext`, `asyncio.to_thread` non-blocking inference, concurrent ViT ‖ OCR execution, server-side crop, optional `user_registration` + `DemoRegistryStage` (`stub` / 7 sample records), explicit `conflict` reconciliation, exact `model_view_box` & 12-layer ViT attention rollout, backend subcode resolution (`A320-214 → A320`), self-contained `FinalResult`, `GET /catalog`, `POST /feedback`, and 81 pytest tests + `ruff` | [`src/app/`](src/app/README.md) |
| **Single-Command Local Stack** | `docker compose up --build` starts `app` + `frontend` by default; `data-pipeline` and `model` moved to `profiles: [pipeline]` | [`docker-compose.yml`](docker-compose.yml), [`Makefile`](Makefile) |

## Setup

All work for the current milestone happens through PRs into `milestone4`. Leave `main` untouched until the milestone is submitted.

### 1. Prerequisites

- Git
- [Docker Desktop](https://docs.docker.com/get-docker/) (or Docker Engine with the Compose plugin on a VM)
- [Node.js 22+](https://nodejs.org/) only if running `src/frontend` natively outside Docker
- [uv](https://docs.astral.sh/uv/) 0.12 or newer, only if you want to run Python packages outside Docker
  (`curl -LsSf https://astral.sh/uv/install.sh | sh`, or `brew install uv`)
- Python 3.11 (uv installs it automatically if missing)

Check `uv --version`. If you have Anaconda, its own older `uv` may shadow the new one; put
`~/.local/bin` (or Homebrew's bin) before `anaconda3/bin` in your `PATH`.

### 2. Clone and switch branch

```bash
git clone git@github.com:sunnyhh/AC215_AeroID.git
cd AC215_AeroID
git switch milestone4
```

### 3. Get the FGVC-Aircraft archive

The dataset (2.75 GB) is not stored in git. Put the archive `fgvc-aircraft-2013b.tar.gz` at
`data/archive/fgvc-aircraft-2013b.tar.gz`, either:

- **From our GCS bucket (team members):** the verified archive is at
  `gs://ac215-aeroid-data/raw/` and the processed dataset under `processed/`.
  The [Vertex pipeline](#vertex-ai-pipeline-objective-3) reads these directly.

- **From the source:** the [FGVC-Aircraft page](https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft/):

  ```bash
  mkdir -p data/archive
  curl -L -o data/archive/fgvc-aircraft-2013b.tar.gz \
    https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft-2013b.tar.gz
  ```

  (or let the pipeline download it: `docker compose run --rm data-pipeline run --download`).

The ingest stage verifies the archive's MD5 (`d4acdd33327262359767eeaa97a4f732`) and extracts it to
`data/raw/`. You do not need to extract it by hand. The whole `data/` directory is gitignored.

The dataset is licensed for non-commercial research only. Do not redistribute the images or display them in the application.

### 4. Run the ML pipeline (optional locally)

```bash
make run          # = docker compose --profile pipeline up --build --abort-on-container-failure data-pipeline model
```

See [Running the Pipeline](#running-the-pipeline) for what this does and how to customise it.

### 5. Python environments (optional, for notebooks and local development)

Each container under `src/` is its own uv project with its own `pyproject.toml`, `uv.lock`, and `.venv`.
Install the one you are working on, for example the model container:

```bash
cd src/model
uv sync --locked
cd ../..
```

Run package entry points with `uv run` from inside that container's directory, e.g.
`uv run aeroid-model --help` or `uv run aeroid-data-pipeline --help`.

For the notebooks, open `notebooks/*.ipynb` in VS Code or Jupyter and select `src/model/.venv/bin/python`
as the kernel, or from the terminal:

```bash
cd src/model
uv run jupyter lab ../../notebooks/01_fgvc_aircraft_exploration.ipynb
```

Notebooks are scratch space. Move anything reusable into the relevant `src/` package and clear outputs before committing.

### 6. Secrets

API keys go in a `.env` file at the repository root. It is gitignored. Never commit keys, model weights (`*.pt`, `*.pth`), or anything under `data/`.

## Running the Pipeline

One command builds the ML images and runs the three offline stages in order:

```bash
make run          # = docker compose --profile pipeline up --build --abort-on-container-failure data-pipeline model
```

| Stage | Container | Reads | Writes |
|---|---|---|---|
| 1. Ingest | `data-pipeline` | `data/archive/fgvc-aircraft-2013b.tar.gz` | `data/raw/fgvc-aircraft-2013b/`, `data/raw/INGEST.json` |
| 2. Preprocess | `data-pipeline` | `data/raw/` | `data/processed/fgvc-aircraft-2013b/` (banner-cropped, 320 px shortest side), `data/processed/manifest.csv`, `data/processed/DATASET_VERSION.json` |
| 3. Train | `model` | `data/processed/` | `data/runs/<model>_<timestamp>/{args,classes,metrics}.json`, `best.pt` |

The `model` container only starts after `data-pipeline` exits successfully (`depends_on: service_completed_successfully`).
Both stages are idempotent: a second `make run` skips extraction and resizing and goes straight to training.
The host `data/` directory is bind-mounted at `/data` in every container, so nothing large is baked into an image.

By default the training stage is a **smoke test**: 1 epoch on 64 random images per split, so the whole
pipeline finishes in a few minutes on a laptop CPU. Environment variables control it:

| Variable | Default | Meaning |
|---|---|---|
| `EPOCHS` | `1` | Training epochs |
| `LIMIT` | `64` | Random images per split; `0` uses the full train (3,334) and val (3,333) splits |
| `BATCH_SIZE` | `16` | Batch size |
| `TRAIN_WORKERS` | `2` | DataLoader worker processes in the model container |
| `PIPELINE_WORKERS` | `4` | Resize worker processes in the data pipeline container |

Examples:

```bash
make pipeline                              # data pipeline only
make train                                 # full baseline: EPOCHS=30 LIMIT=0 BATCH_SIZE=32
EPOCHS=3 LIMIT=500 docker compose up model # a short real run
make app                                   # web app at http://localhost:8000 (serves the trained ViT; stub if no model is configured)
docker compose run --rm model --help       # all training flags (model name, lr, --freeze-backbone, ...)
docker compose run --rm data-pipeline preprocess --force --shortest-side 384
make logs                                  # logs from the last run
make evidence                              # copy logs + output artifacts into docs/milestone2/
```

Training inside Docker uses CPU-only PyTorch wheels (see `src/model/pyproject.toml`), which keeps the
image under 2 GB (1.7 GB) instead of over 5 GB. For a full 30-epoch run use a GPU VM, or run the model package natively on a Mac,
where it uses the MPS backend:

```bash
cd src/model && uv run aeroid-model --epochs 30 --batch-size 32
```

Pretrained weights (`timm/vit_small_patch16_224.augreg_in21k_ft_in1k`, 88 MB) are downloaded from the
Hugging Face Hub on first use and cached in the `hf-cache` Docker volume.

### Evidence from a run

`docs/milestone2/` holds the Milestone 2 evidence:

- `pipeline_run.log`, `INGEST.json`, `DATASET_VERSION.json`, `manifest_head.csv`: output of a complete
  `make run` on a laptop (pipeline plus the smoke-test training).
- `args.json`, `metrics.json`: the full 30-epoch fine-tuning run (Colab T4, same package and dataset
  version), best validation mean per-class accuracy 64.6%.
- `EXPERIMENTS.md`: the experiment log, with dataset, hyperparameters, model version, results, and the
  planned next iteration.
- `running_containers.png`, `app_screenshot.png`: the three containers in Docker Desktop and the app
  running at `http://localhost:8000`.

## Changes since Milestone 2

Milestone 2 ran everything locally with a stub `/predict`. Milestone 3 adds, by objective:

| # | Objective | What changed | Code | Evidence |
|---|---|---|---|---|
| 1 | Training on Vertex AI + W&B | `train.py` reads/writes `gs://`, logs to W&B, AMP, 384 px box-crop recipe; CUDA image on Cloud Build; four Vertex custom jobs, best 70.9% val (MS2: 64.6%) | [`src/model/`](src/model/), [`vertex/train_job.yaml`](vertex/train_job.yaml) | [`wandb_training_run.png`](docs/milestone3/wandb_training_run.png), `runs/<run>/metrics.json` in GCS |
| 2 | Cloud Run deployment | App serves the trained ViT from GCS; Cloud Build → Artifact Registry → Cloud Run, least-privilege service account | [`src/app/`](src/app/), [`cloudbuild.yaml`](src/app/cloudbuild.yaml) | [`curl_predict.png`](docs/milestone3/curl_predict.png), [`web_ui.png`](docs/milestone3/web_ui.png) |
| 3 | Vertex AI Pipeline | Data pipeline gains `gs://` mode (download archive, extract, preprocess, publish); KFP v2 pipeline chains preprocess → 1-epoch train → evaluate as Vertex custom jobs | [`vertex/pipeline.py`](vertex/pipeline.py), [`src/data_pipeline/`](src/data_pipeline/) | [`vertex_pipeline.png`](docs/milestone3/vertex_pipeline.png), [`pipeline_run.json`](docs/milestone3/pipeline_run.json) |
| 4 | Monitoring | One JSON log line per request to Cloud Logging; `/health` uptime check, alert policy (uptime failure or any 5xx) emailing the team | [`api.py`](src/app/src/aeroid_app/api.py), [`monitoring/alert_policy.yaml`](monitoring/alert_policy.yaml) | Cloud Monitoring console |
| 5 | Working API | `/predict` returns variant, family, manufacturer and confidence from the real model; 11 tests | [`src/app/README.md`](src/app/README.md), [`tests/`](src/app/tests/) | [`curl_predict.png`](docs/milestone3/curl_predict.png) |

Also: the data pipeline tests grew from 0 to 21 and the pipeline package has 16; `docs/milestone3/`
holds all MS3 evidence. OCR, registry lookup and the LLM step remain `null` in the API until MS4.

## Training on Vertex AI (Objective 1)

`src/model` is one uv project that runs unchanged on a laptop, in Docker, or on Vertex AI. On Vertex it
reads `gs://ac215-aeroid-data/processed`, writes `gs://ac215-aeroid-data/runs/<run>/` (`args.json`,
`classes.json`, `metrics.json`, `best.pt`, `wandb.json`) and logs every epoch to
[W&B project `aeroid`](https://forge.coreweave.com/wandb/sunny_li-harvard-university/aeroid).
The W&B key lives in Secret Manager (`wandb-api-key`); the job reads it through `$WANDB_SECRET`, so no
key is baked into an image or YAML.

```bash
make gcp-build-model-gpu TAG=v4        # CUDA image -> us-central1-docker.pkg.dev/ac215-aeroid/aeroid/model-gpu:v4
make vertex-train RUN=<name>           # submit vertex/train_job.yaml (n1-standard-8 + one T4)
make vertex-jobs                       # list jobs;  make vertex-logs JOB=<id> streams one
make vertex-eval RUN=<name>            # score val + test from the bucket, write runs/<name>/eval.json, attach to W&B
```

[`vertex/train_job.yaml`](vertex/train_job.yaml) holds the full recipe: `vit_small_patch16_384`, 384 px,
`--crop-to-box`, strong augmentation, AMP, 30 epochs, batch 32, `--require-cuda` so a job without a GPU
fails fast instead of training on CPU. Runs so far:

| Run | Recipe | Best val mean per-class acc |
|---|---|---|
| `vit-s16-squash-strong-e15` | 224 px, squash, 15 epochs | 58.6% |
| `vit-s16-squash-strong-e50` | 224 px, squash, 50 epochs | 61.1% |
| `vit-s16-crop-strong-e30` | 224 px, centre crop, 30 epochs | 65.0% |
| **`vit-s16-384-box-strong-e30`** | **384 px, crop to bounding box, 30 epochs** | **70.9%** (served by the app) |

## Deployment on Cloud Run (Objective 2)

The app image is built on Cloud Build and deployed to Cloud Run as service `aeroid-app`
(`us-central1`, 2 vCPU / 2 GiB, public, min 1 instance during grading so the first request does not wait
for the ~30 s model download). It runs as `aeroid-app@…`, a service account that can only read the bucket,
and picks its model from `AEROID_MODEL_URI`, so a new model is a settings change, not a rebuild.

```bash
cd src/app
gcloud builds submit --config cloudbuild.yaml --substitutions _TAG=v1 .
gcloud run deploy aeroid-app --image=us-central1-docker.pkg.dev/ac215-aeroid/aeroid/app:v1 --region=us-central1 ...
```

The full command, the settings table, redeploy and rollback are in
[src/app/README.md](src/app/README.md#deploy-to-cloud-run).

## Vertex AI Pipeline (Objective 3)

```mermaid
flowchart LR
    raw["GCS raw/ + INGEST.json"] --> pre["Preprocess · CPU"]
    pre --> processed["GCS processed/ + DATASET_VERSION.json"]
    processed --> train["Train · T4 · 1 epoch"]
    train --> run["GCS runs/unique-name/ · checkpoint + metrics"]
    run --> eval["Evaluate · T4"]
    eval --> results["eval.json + W&B results"]
```

The pipeline is defined in [vertex/pipeline.py](vertex/pipeline.py) and reuses the containers above:
preprocess runs `data-pipeline:v2` on a 4-vCPU machine; train and evaluate run `model-gpu:v4` on an
`n1-standard-8` with one T4 (evaluate overrides the entrypoint with `aeroid-model-eval`). All steps run
in `us-central1` as `aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com`. Caching is disabled and the
steps are explicitly ordered because they exchange files through GCS, not KFP artifacts.

**Evidence.** Run `pipeline-demo-20261111-200929-16424bc7` succeeded in 16 minutes:
[`docs/milestone3/vertex_pipeline.png`](docs/milestone3/vertex_pipeline.png) (console DAG, 3/3 steps green) and
[`docs/milestone3/pipeline_run.json`](docs/milestone3/pipeline_run.json) (submission record). Its outputs are
in `gs://ac215-aeroid-data/runs/pipeline-demo-20261111-200929-16424bc7/`; the one-epoch model scores
15.5% val / 16.3% test mean per-class accuracy, as expected for a demo. Two earlier submissions failed and
led to fixes in this branch: a missing `serviceAccountTokenCreator` grant (below), and `raw/` in the bucket
holding the tar.gz rather than the extracted tree (cloud mode now extracts it).

**Runtime IAM** on `aeroid-vertex`, beyond its `storage.objectAdmin` on the bucket and `secretAccessor` on `wandb-api-key`:

| Grant | Scope | Why |
|---|---|---|
| `roles/aiplatform.user` | project | create custom jobs, write pipeline lineage to the metadata store |
| `roles/storage.legacyBucketReader` | bucket | Vertex validates the pipeline-root bucket at submission |
| `roles/iam.serviceAccountUser` on itself | service account | the pipeline launches each step as the same identity |
| `roles/iam.serviceAccountTokenCreator` for the Vertex service agent (`service-327757858675@gcp-sa-aiplatform.iam.gserviceaccount.com`) | service account | lets Vertex mint tokens for the pipeline identity; without it submission fails with "Failed to create pipeline job" |

Authenticate locally once (the browser handles your school sign-in):

```bash
gcloud auth login --update-adc
gcloud config set project ac215-aeroid
```

Install dependencies, test, and compile without submitting any cloud jobs:

```bash
uv sync --project src/data_pipeline --locked
uv sync --project vertex --locked
make test-pipeline
make vertex-pipeline-compile
```

Publish a new data image after any `src/data_pipeline` changes. The target refuses
to overwrite an existing tag; increment `DATA_PIPELINE_TAG` for subsequent builds:

```bash
make gcp-build-data-pipeline DATA_PIPELINE_TAG=v3
```

Submit and wait for completion (one T4 is shared with `make vertex-train`, so run one GPU job at a time):

```bash
make vertex-pipeline DATA_PIPELINE_TAG=v2
```

The command generates a unique run name, compiles `vertex/pipeline.yaml`, submits
the pipeline, and waits for its result. Optional overrides include
`PIPELINE_RUN=ms3-demo-<unique-suffix>`, `PROJECT`, `BUCKET`, `PIPELINE_ROOT`, and
`PIPELINE_SERVICE_ACCOUNT`. The submission checks that the run prefix is unused.
`TAG` selects the existing model image; `DATA_PIPELINE_TAG` selects the preprocessing
image. The demo always uses one epoch. It does not use the older
`make vertex-train RUN=...` target, whose YAML fixes the training run name and epochs.

The pipeline root is `gs://ac215-aeroid-data/pipeline-root/`; model outputs are under
`gs://ac215-aeroid-data/runs/<unique-name>/`. Explicit task dependencies and disabled
KFP caching ensure each step completes before the next starts. Preprocessing writes
the shared `processed/` prefix, so avoid concurrent preprocessing runs or changing
that dataset while another training job reads it. See the
[data pipeline README](src/data_pipeline/README.md) for GCS commands and cache behavior.

## Monitoring (Objective 4)

- **Logs.** Every request writes one JSON line (`message`, `latency_ms`, `variant`, `confidence`,
  `is_stub`, `image_bytes`) to stdout; Cloud Run forwards it to Cloud Logging as `jsonPayload.*`.

  ```bash
  gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="aeroid-app" AND jsonPayload.message="prediction"' \
    --limit=5 --format="table(timestamp, jsonPayload.variant, jsonPayload.confidence, jsonPayload.latency_ms)"
  ```

- **Uptime check** `AeroID health` requests `/health` every 5 minutes and expects `"status":"ok"`.
- **Alert policy** `AeroID service degraded` ([monitoring/alert_policy.yaml](monitoring/alert_policy.yaml))
  emails the team when the uptime check fails or Cloud Run returns any 5xx.
  Create or update it with `gcloud monitoring policies create --policy-from-file=monitoring/alert_policy.yaml`.
- **Dashboards.** Request count, latency and instance count are on the service's Metrics tab in the
  Cloud Run console; uptime and alerts under Monitoring.

## API (Objective 5)

| Method | Path | Description |
|---|---|---|
| GET | `/health` | `{"status":"ok","model":"vit-s16-384-box-strong-e30"}` |
| POST | `/predict` | multipart `file` (JPEG/PNG/WebP ≤ 10 MB) → variant, family, manufacturer, confidence |
| GET | `/docs` | Swagger UI |
| GET | `/` | Upload page |

```bash
URL=https://aeroid-app-327757858675.us-central1.run.app
curl -s $URL/health
curl -s -F "file=@photo.jpg" $URL/predict | python3 -m json.tool
```

Input/output schema, error codes and an example response are in
[src/app/README.md](src/app/README.md#api). Tests: `cd src/app && uv run pytest` (11 tests, including the
real-model path with a tiny checkpoint).

## Testing and CI

Every push and pull request runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml)
on GitHub Actions. The run fails if any step fails.

| Step | Tool | What it checks |
|---|---|---|
| Install | `uv sync --locked` | The exact versions in `src/app/uv.lock` |
| Lint | `ruff check src tests` | Style errors and common bugs |
| Tests | `pytest` | 171 tests in `src/app/tests/` (API, pipeline, OCR, LLM, contribute, site) |
| Coverage gate | `pytest-cov --cov-fail-under=70` | At least 70% of `aeroid_app` is run by the tests (currently 93%) |
| Frontend lint | `npm run lint` (ESLint) | Style errors and common bugs in `src/frontend` |
| Frontend tests | `npm test` (Vitest) | 29 tests in `src/frontend/src/test/` |
| Frontend build | `npm run build` (TypeScript + Vite) | Type errors; the site builds for production (Node 22, as in the Dockerfile) |
| System test | `docker compose up --build --wait` + `curl` | The full app starts with one command; a photo uploaded through the frontend (`:3000/api/predict`) gets an answer from the backend |

### Testing strategy

| Level | What it checks | Where |
|---|---|---|
| Unit | One function or stage on its own (OCR picking, LLM prompt and reply parsing, pipeline stages) | `src/app/tests/test_ocr.py`, `test_llm.py`, `test_pipeline.py` |
| Integration | The real FastAPI app in-process via `TestClient`: endpoints, request validation, response shapes | `src/app/tests/test_api.py`, `test_contribute.py`, `test_site.py` |
| Frontend | React components and pages render and behave correctly | `src/frontend/src/test/App.test.tsx` (Vitest) |
| System (end-to-end) | The running containers: frontend on `:3000`, backend on `:8000`, a photo through `/api/predict` | `system` job in `.github/workflows/ci.yml` |

The system test runs in stub mode (no model weights or cloud credentials in CI), so it checks the
wiring of the whole app, not the model's accuracy.

Run the same checks locally:

```bash
cd src/app
uv sync --locked
uv run --locked ruff check src tests
uv run --locked --with pytest-cov pytest --cov=aeroid_app --cov-report=term --cov-fail-under=70
```

Frontend, locally (Node 22):

```bash
cd src/frontend
npm ci
npm run lint
npm test
npm run build
```

CI runs six parallel jobs: backend, frontend, system, data-pipeline, vertex-pipeline and model (lint only).



## Known Issues and Limitations

| Area | Limitation |
|---|---|
| Classifier coverage | The ViT knows the 100 FGVC-Aircraft variants (an older dataset). Newer types such as the A350, 787 or A320neo depend on OCR, the registry and the LLM |
| Training vs serving | The model was trained on bounding-box crops, but the app receives full photos. The eval transform (resize to 439 px, center crop 384 px) can trim the nose and tail of wide side-profile shots, so accuracy on real photos is lower than the 70.9% validation score |
| Registry | A bundled OpenSky snapshot (`registration_types.json`) that only covers registrations of known types; other registrations are reported as not found |
| OCR | Reads a registration only when it is visible and legible; small or distant text is often missed |
| LLM verdict | Needs Vertex AI. It has a 15 s timeout and a 500 calls/day cap; when it is unavailable or unsure, the classifier's answer is used. It must pick from the known-type list, so it can still choose a close but wrong type |
| CI | Runs in stub mode (no model weights or cloud credentials), so the real model, OCR engine and Gemini calls are not exercised in CI. See [`docs/milestone5/TEST_COVERAGE.md`](docs/milestone5/TEST_COVERAGE.md) |
| Model training code | `src/model` has no unit tests yet (lint only in CI); training is validated through Vertex AI |


## Data Versioning

Data never enters git; the pipeline records *which* data each artifact came from instead:

- `data/raw/INGEST.json` records the source URL, archive path and whether the archive MD5 matched the
  expected `d4acdd33327262359767eeaa97a4f732`.
- `data/processed/DATASET_VERSION.json` records a 12-character `version_id` derived from the archive
  MD5, the preprocessing parameters (banner crop, 320 px shortest side, JPEG quality 90, pipeline
  version) and the SHA-256 of `manifest.csv`. Changing any of these changes the id.
- Every training run copies that version into its `args.json` and `metrics.json` under
  `dataset_version`, so a model checkpoint can always be traced back to the exact processed data.
- Images are only ever read from `data/processed/`, which is fully regenerable from the archive with
  `docker compose run --rm data-pipeline run --force`.

The current dataset version is listed in `docs/milestone2/DATASET_VERSION.json`.

## Running on a VM

On any Linux VM (for example a GCP `e2-standard-4` or a GPU instance):

```bash
sudo apt-get update && sudo apt-get install -y git docker.io docker-compose-v2
sudo usermod -aG docker $USER && newgrp docker
git clone git@github.com:sunnyhh/AC215_AeroID.git && cd AC215_AeroID && git switch milestone3
mkdir -p data/archive            # then scp the archive here, or use --download
docker compose run --rm data-pipeline run --download
make run
```

## Repository Layout

```
AC215_AeroID/
├── docker-compose.yml        # default: app (:8000) + frontend (:3000); ML under profiles: [pipeline]
├── .env.example              # optional weight/threshold overrides (none needed by default)
├── Makefile                  # make up / build / run / pipeline / train / test-app / check-frontend
├── README.md
├── vertex/                   # train_job.yaml (MS3 Obj 1), pipeline.py + tests (MS3 Obj 3)
├── monitoring/               # Cloud Monitoring alert policy
├── docs/
│   ├── app_wireframe.md      # MS2 app wireframe and request flow
│   ├── milestone2/           # experiment log, run artifacts, screenshots
│   ├── milestone3/           # MS3 evidence: screenshots, pipeline_run.json
│   └── milestone4/           # Deliverable 1: DESIGN.md, PDF, live screenshots
├── notebooks/
│   ├── 01_fgvc_aircraft_exploration.ipynb   # dataset exploration and validation
│   └── 02_vit_finetune.ipynb                # fine-tuning scratch work (now in src/model)
├── src/
│   ├── frontend/             # container 1: React + Vite + TS + Tailwind + Nginx (:3000)
│   │   ├── Dockerfile
│   │   ├── nginx.conf        # SPA fallback + /api/ reverse proxy -> app:8000
│   │   ├── public/           # favicon
│   │   └── src/              # Identify, CropCanvas, AnswerPanel, Contribute, Catalog/History/Details drawers
│   ├── app/                  # container 2: FastAPI backend API (:8000)
│   │   ├── Dockerfile
│   │   ├── pyproject.toml, uv.lock
│   │   ├── tests/            # 81 pytest tests: API v2 contract, attention rollout, registry cache, pipeline protocols, feedback, contribute
│   │   └── src/aeroid_app/
│   │       ├── api.py        # /, /health, /catalog, /predict, /feedback, CORS, structured logs
│   │       ├── model.py      # ViT loader (local/GCS), server crop, top-K, family rollup
│   │       ├── taxonomy.py   # 197-class taxonomy + backend subcode resolver
│   │       ├── feedback.py   # request_id-linked JSONL verdict store
│   │       ├── pipeline/     # schemas.py, stages.py (PipelineContext), orchestrator.py (singleton)
│   │       └── contribute.py # /contribute/* field dataset API
│   ├── data_pipeline/        # container 3 (pipeline profile): ingest + preprocess + convert-2026
│   │   ├── Dockerfile
│   │   ├── pyproject.toml, uv.lock
│   │   └── src/aeroid_data_pipeline/
│   │       ├── cli.py        # aeroid-data-pipeline {ingest|preprocess|run|convert-2026}
│   │       ├── gcs.py        # bucket download/upload helpers
│   │       ├── ingest.py     # verify MD5, extract archive, write INGEST.json
│   │       ├── preprocess.py # validate labels, crop + resize, manifest, DATASET_VERSION.json
│   │       └── common.py
│   └── model/                # container 4 (pipeline profile): training + evaluation (laptop, Docker, Vertex AI)
│       ├── Dockerfile
│       ├── pyproject.toml, uv.lock
│       └── src/aeroid_model/
│           ├── data.py       # torchvision transforms
│           ├── eval.py       # aeroid-model-eval: score val + test, write eval.json, attach to W&B
│           ├── gcs.py        # bucket download/upload helpers
│           └── train.py      # aeroid-model: ViT fine-tuning, writes metrics + best.pt
└── data/                     # gitignored
    ├── archive/              # fgvc-aircraft-2013b.tar.gz
    ├── raw/                  # extracted dataset + INGEST.json
    ├── processed/            # resized images, manifest.csv, DATASET_VERSION.json
    └── runs/                 # one directory per training run
```

## AI Disclaimer
Code in this repository was developed with AI assistance (Claude and Codex) and reviewed by the team.
