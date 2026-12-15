# AeroID

> **Harvard AC 215**: Tool-Augmented Aircraft Identification
> **Team #100**: Allen Xu, Jeff Dai, Saurabh Saugar, Sunny Li

AeroID identifies the exact aircraft variant in a photograph, for example a *Boeing 737-800* rather than
just "a Boeing". A fine-tuned Vision Transformer looks at the shape of the aircraft, OCR reads the
registration painted on it, a registry lookup checks that registration, and a language model weighs
all of the evidence to give the final answer.

- **Live app (Cloud Run):** https://aeroid-app-327757858675.us-central1.run.app
- **Kubernetes (GKE):** the same app on a GKE Autopilot cluster; see [Kubernetes](#kubernetes-gke)
- **Best model:** `vit-s16-384-box-strong-e30`, 70.9% validation mean per-class accuracy over 100 variants
- **Design document:** [`docs/milestone4/DESIGN.md`](docs/milestone4/DESIGN.md)
  ([PDF](docs/milestone4/AeroID_Application_Design_Document.pdf))

## Contents

1. [How it works](#how-it-works)
2. [Quick start](#quick-start)
3. [Setup](#setup)
4. [Using the app](#using-the-app)
5. [Deployment](#deployment)
6. [ML workflow](#ml-workflow)
7. [Testing and CI](#testing-and-ci)
8. [Monitoring](#monitoring)
9. [Known issues and limitations](#known-issues-and-limitations)
10. [Repository layout](#repository-layout)
11. [Milestone history](#milestone-history)

## How it works

A photo uploaded in the web app is sent to the backend at `/api/predict`. Nginx forwards the request to
the FastAPI service, which runs a five-stage pipeline:

| Stage | What it does | Code |
|---|---|---|
| Vision | The ViT predicts the variant from the aircraft's shape | `src/app/src/aeroid_app/model.py` |
| OCR | RapidOCR reads the registration (for example `9N-AHR`) | `ocr.py` |
| Registry | Looks the registration up in a bundled OpenSky snapshot | `registration_types.py` |
| Router | Applies confidence thresholds (35% / 50% / 65%) to choose variant, family or "uncertain" | `pipeline/stages.py` |
| Synthesis | Gemini on Vertex AI weighs the photo and the evidence; if it is unsure or unavailable, the classifier decides | `llm.py`, `pipeline/llm_synthesis.py` |

Vision and OCR run at the same time. The answer returns as JSON and the frontend shows it together with
the evidence from each stage.

## Quick start

Start the full application (React/Nginx frontend on `:3000`, FastAPI backend on `:8000`) with one command:

```bash
git clone git@github.com:sunnyhh/AC215_AeroID.git
cd AC215_AeroID
git switch main
docker compose up --build   # or: make up
```

- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000 (Swagger UI at `/docs`)

If trained weights exist under `data/runs/<run>/`, or `AEROID_MODEL_URI` is set in `.env` (see
[`.env.example`](.env.example)), the backend serves the real model. Without weights it starts in
**stub mode**, so every screen and flow can still be tested.

## Setup

### Prerequisites

- Git
- [Docker Desktop](https://docs.docker.com/get-docker/) (or Docker Engine with the Compose plugin)
- [Node.js 22+](https://nodejs.org/), only to run `src/frontend` outside Docker
- [uv](https://docs.astral.sh/uv/) 0.12 or newer, only to run the Python packages outside Docker
  (`curl -LsSf https://astral.sh/uv/install.sh | sh`, or `brew install uv`)
- Python 3.11 (uv installs it automatically if missing)

If you use Anaconda, its older `uv` may shadow the new one. Put `~/.local/bin` (or Homebrew's `bin`)
before `anaconda3/bin` in your `PATH`.

### Branches

The final project lives on `main`. New work happens on feature branches and is merged into `main`
through pull requests. CI runs on every push and pull request.

### Dataset

The FGVC-Aircraft archive (2.75 GB) is not stored in git. Place `fgvc-aircraft-2013b.tar.gz` at
`data/archive/fgvc-aircraft-2013b.tar.gz`:

- **Team members:** the verified archive is in `gs://ac215-aeroid-data/raw/` and the processed dataset
  in `processed/`. The Vertex pipeline reads these directly.
- **From the source:**

  ```bash
  mkdir -p data/archive
  curl -L -o data/archive/fgvc-aircraft-2013b.tar.gz \
    https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft-2013b.tar.gz
  ```

  Or let the pipeline download it: `docker compose run --rm data-pipeline run --download`.

The ingest stage checks the archive's MD5 (`d4acdd33327262359767eeaa97a4f732`) and extracts it to
`data/raw/`. The whole `data/` directory is gitignored. The dataset is licensed for non-commercial
research only; do not redistribute the images or display them in the application.

### Python environments

Each container under `src/` is its own uv project with its own `pyproject.toml`, `uv.lock` and `.venv`.
Install the one you are working on, for example:

```bash
cd src/model
uv sync --locked
uv run aeroid-model --help
```

For the notebooks, select `src/model/.venv/bin/python` as the kernel, or run
`uv run jupyter lab ../../notebooks/01_fgvc_aircraft_exploration.ipynb` from `src/model`. Notebooks are
scratch space; move reusable code into the relevant `src/` package.

### Secrets

API keys go in a `.env` file at the repository root, which is gitignored. Never commit keys, model
weights (`*.pt`, `*.pth`) or anything under `data/`.

### Running on a VM

```bash
sudo apt-get update && sudo apt-get install -y git docker.io docker-compose-v2
sudo usermod -aG docker $USER && newgrp docker
git clone git@github.com:sunnyhh/AC215_AeroID.git && cd AC215_AeroID && git switch main
docker compose run --rm data-pipeline run --download
make run
```

## Using the app

**Web app.** Upload or take a photo on the Identify page. The result shows the aircraft type, how sure
the app is, and the evidence from each stage. Other pages: Hangar, Play, Gallery, Ask and Contribute.

**API.**

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Service status, loaded model and the state of each pipeline stage |
| POST | `/predict` | Multipart `file` (JPEG, PNG or WebP, up to 10 MB); returns the evidence from each stage and the final answer |
| GET | `/catalog` | The aircraft types the app knows |
| POST | `/feedback` | Records whether an answer was correct |
| GET | `/docs` | Swagger UI with every endpoint |

```bash
URL=https://aeroid-app-327757858675.us-central1.run.app
curl -s $URL/health
curl -s -F "file=@photo.jpg" $URL/predict | python3 -m json.tool
```

Request and response schemas and error codes are in [`src/app/README.md`](src/app/README.md#api).

## Deployment

### Cloud Run

The app image is built with Cloud Build, stored in Artifact Registry and deployed to Cloud Run as
service `aeroid-app` (`us-central1`, 2 vCPU / 2 GiB, minimum 1 instance so the first request does not
wait for the model download). It runs as the service account `aeroid-app@`, which can only read the
bucket, and loads its model from `AEROID_MODEL_URI`, so a new model is a settings change, not a rebuild.

```bash
cd src/app
gcloud builds submit --config cloudbuild.yaml --substitutions _TAG=v1 .
gcloud run deploy aeroid-app --image=us-central1-docker.pkg.dev/ac215-aeroid/aeroid/app:v1 --region=us-central1 ...
```

The full command, settings, redeploy and rollback are in
[`src/app/README.md`](src/app/README.md#deploy-to-cloud-run).

### Kubernetes (GKE)

The app also runs on a GKE Autopilot cluster with the same image and settings as Cloud Run. The
manifests are in [`k8s/`](k8s/): a Deployment (real model from GCS, `/health` readiness probe) and a
LoadBalancer Service (public port 80 to container port 8000).

```bash
# 1. Create the cluster (once)
gcloud services enable container.googleapis.com
gcloud container clusters create-auto aeroid-cluster --region us-central1
gcloud container clusters get-credentials aeroid-cluster --region us-central1

# 2. Workload Identity: pods act as aeroid-app@ (bucket read-only), with no keys
kubectl create serviceaccount aeroid-app
kubectl annotate serviceaccount aeroid-app iam.gke.io/gcp-service-account=aeroid-app@ac215-aeroid.iam.gserviceaccount.com
# Run once by a project owner:
# gcloud iam service-accounts add-iam-policy-binding aeroid-app@ac215-aeroid.iam.gserviceaccount.com \
#   --role roles/iam.workloadIdentityUser --member "serviceAccount:ac215-aeroid.svc.id.goog[default/aeroid-app]"

# 3. Deploy and check
kubectl apply -f k8s/
kubectl get pods
kubectl get service aeroid-app    # EXTERNAL-IP is the public address
```

**Scaling.** The deployment was scaled from 1 to 3 replicas and back to 1 while the public address kept
serving requests. Logs and screenshots are in [`docs/milestone5/scaling/`](docs/milestone5/scaling/).

```bash
kubectl scale deployment aeroid-app --replicas=3
kubectl get pods -w
kubectl scale deployment aeroid-app --replicas=1
```

**Clean up** when the cluster is no longer needed (it is billed while it runs):

```bash
gcloud container clusters delete aeroid-cluster --region us-central1
```

## ML workflow

### Local pipeline

One command builds the ML images and runs the offline stages in order:

```bash
make run    # = docker compose --profile pipeline up --build --abort-on-container-failure data-pipeline model
```

| Stage | Container | Reads | Writes |
|---|---|---|---|
| 1. Ingest | `data-pipeline` | `data/archive/fgvc-aircraft-2013b.tar.gz` | `data/raw/fgvc-aircraft-2013b/`, `data/raw/INGEST.json` |
| 2. Preprocess | `data-pipeline` | `data/raw/` | `data/processed/` (banner-cropped, 320 px shortest side), `manifest.csv`, `DATASET_VERSION.json` |
| 3. Train | `model` | `data/processed/` | `data/runs/<model>_<timestamp>/` (`args.json`, `classes.json`, `metrics.json`, `best.pt`) |

The `model` container starts only after `data-pipeline` succeeds. Both stages are idempotent, and the
host `data/` directory is mounted at `/data`, so nothing large is baked into an image.

By default training is a **smoke test** (1 epoch, 64 images per split) that finishes in minutes on a
laptop. Environment variables control it:

| Variable | Default | Meaning |
|---|---|---|
| `EPOCHS` | `1` | Training epochs |
| `LIMIT` | `64` | Random images per split; `0` uses the full train (3,334) and val (3,333) splits |
| `BATCH_SIZE` | `16` | Batch size |
| `TRAIN_WORKERS` | `2` | DataLoader workers in the model container |
| `PIPELINE_WORKERS` | `4` | Resize workers in the data pipeline container |

```bash
make pipeline                              # data pipeline only
make train                                 # full baseline: EPOCHS=30 LIMIT=0 BATCH_SIZE=32
EPOCHS=3 LIMIT=500 docker compose up model # a short real run
docker compose run --rm model --help       # all training flags
make logs                                  # logs from the last run
```

Training in Docker uses CPU-only PyTorch wheels to keep the image under 2 GB. For a full run, use a GPU
(Vertex AI, below) or run the package natively on a Mac with the MPS backend:
`cd src/model && uv run aeroid-model --epochs 30 --batch-size 32`.

### Training on Vertex AI

`src/model` runs unchanged on a laptop, in Docker or on Vertex AI. On Vertex it reads
`gs://ac215-aeroid-data/processed`, writes `gs://ac215-aeroid-data/runs/<run>/` and logs every epoch to
[W&B project `aeroid`](https://forge.coreweave.com/wandb/sunny_li-harvard-university/aeroid). The W&B
key is kept in Secret Manager (`wandb-api-key`), never in an image or YAML file.

```bash
make gcp-build-model-gpu TAG=v4    # CUDA image in Artifact Registry
make vertex-train RUN=<name>       # submit vertex/train_job.yaml (n1-standard-8 + one T4)
make vertex-jobs                   # list jobs; make vertex-logs JOB=<id> streams one
make vertex-eval RUN=<name>        # score val + test, write runs/<name>/eval.json, attach to W&B
```

| Run | Recipe | Best val mean per-class accuracy |
|---|---|---|
| `vit-s16-squash-strong-e15` | 224 px, squash, 15 epochs | 58.6% |
| `vit-s16-squash-strong-e50` | 224 px, squash, 50 epochs | 61.1% |
| `vit-s16-crop-strong-e30` | 224 px, centre crop, 30 epochs | 65.0% |
| **`vit-s16-384-box-strong-e30`** | **384 px, crop to bounding box, 30 epochs** | **70.9%** (served by the app) |

### Vertex AI pipeline

```mermaid
flowchart LR
    raw["GCS raw/ + INGEST.json"] --> pre["Preprocess · CPU"]
    pre --> processed["GCS processed/ + DATASET_VERSION.json"]
    processed --> train["Train · T4"]
    train --> run["GCS runs/unique-name/ · checkpoint + metrics"]
    run --> eval["Evaluate · T4"]
    eval --> results["eval.json + W&B results"]
    results --> gate{"Gate · val accuracy ≥ 0.70?"}
    gate -- yes --> deploy["Roll out to GKE"]
    gate -- no --> keep["Keep the current model"]
```

The pipeline is defined in [`vertex/pipeline.py`](vertex/pipeline.py) and reuses the containers above.
Preprocessing runs on a 4-vCPU machine; training and evaluation run on an `n1-standard-8` with one T4.
All steps run in `us-central1` as `aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com`. A demo run
(`pipeline-demo-20261111-200929-16424bc7`) completed all three steps in 16 minutes; see
[`docs/milestone3/vertex_pipeline.png`](docs/milestone3/vertex_pipeline.png).

```bash
gcloud auth login --update-adc
gcloud config set project ac215-aeroid
uv sync --project src/data_pipeline --locked
uv sync --project vertex --locked
make test-pipeline                          # tests, no cloud jobs
make vertex-pipeline-compile                # compile only
make vertex-pipeline DATA_PIPELINE_TAG=v2   # submit and wait
```

**IAM for `aeroid-vertex`**, in addition to `storage.objectAdmin` on the bucket and `secretAccessor` on
`wandb-api-key`:

| Grant | Scope | Why |
|---|---|---|
| `roles/aiplatform.user` | project | Create custom jobs and write pipeline metadata |
| `roles/storage.legacyBucketReader` | bucket | Vertex validates the pipeline-root bucket at submission |
| `roles/iam.serviceAccountUser` on itself | service account | Each step runs as the same identity |
| `roles/iam.serviceAccountTokenCreator` for the Vertex service agent | service account | Lets Vertex mint tokens for the pipeline identity |

See the [data pipeline README](src/data_pipeline/README.md) for GCS commands and cache behaviour.

### Automated retraining and the deployment gate

[`.github/workflows/retrain.yml`](.github/workflows/retrain.yml) retrains the classifier and deploys the
result only if it is good enough.

| Trigger | When it runs |
|---|---|
| Codebase update | A change to `src/model/**`, `src/data_pipeline/**` or `vertex/**` is merged into `main` |
| New data | Every Monday the workflow compares `raw/INGEST.json` in the bucket with the copy the last retraining used (`retrain/LAST_DATA.json`) and runs only if the data was re-ingested |
| Manual | "Run workflow" in the Actions tab, with the number of epochs and the threshold as inputs |

Each run:

1. Builds the data and model images from the commit and pushes them to Artifact Registry.
2. Runs the Vertex AI pipeline above (preprocess, train, evaluate) and waits for it.
3. The pipeline's last step, the **gate**, reads `eval.json` and writes its decision to
   `gs://ac215-aeroid-data/runs/<run>/gate.json`.
4. If the decision is `deploy`, the workflow points the GKE deployment at the new run
   (`kubectl set env deployment/aeroid-app AEROID_MODEL_URI=...`) with a rolling update, and rolls back
   if the new pods do not become healthy. If it is `reject`, nothing is deployed and the app keeps
   serving the current model.

**Metric and threshold**

| | |
|---|---|
| Metric | Mean per-class accuracy on the validation split (`splits.val.mean_per_class_acc` in `eval.json`). Per-class, so that common variants cannot hide weak ones |
| Threshold | **0.70** (`MIN_VAL_ACC` in [`vertex/pipeline.py`](vertex/pipeline.py), override with `--min-val-acc`) |
| Why 0.70 | The served model (`vit-s16-384-box-strong-e30`) scores 0.709. A new model must be about as good as the one it replaces; the three earlier recipes (0.586, 0.611, 0.650) would all be rejected |

Automatic runs (codebase update and new data) are switched on with the repository variable
`RETRAIN_ENABLED=true` (Settings → Secrets and variables → Actions → Variables). While it is unset they
are skipped, so no GPU time is spent unattended; manual runs always work. Automatic runs train for `RETRAIN_EPOCHS` epochs (a repository variable). It defaults to 1 to protect the
cloud budget, and a 1-epoch model cannot pass the gate, so set it to 30 for automatic runs that can
replace the served model. The same pipeline can be run by hand:

```bash
uv run --project vertex --locked python vertex/pipeline.py --epochs 30 --min-val-acc 0.70
```

`github-deployer@` needs three grants beyond those for continuous deployment: `roles/aiplatform.user` on
the project, `roles/storage.objectAdmin` and `roles/storage.legacyBucketReader` on the bucket, and
`roles/iam.serviceAccountUser` on `aeroid-vertex@`.

### Data versioning

Data never enters git. Instead, the pipeline records which data each artifact came from:

- `data/raw/INGEST.json` records the source, archive path and whether the MD5 matched.
- `data/processed/DATASET_VERSION.json` holds a 12-character `version_id` derived from the archive MD5,
  the preprocessing parameters and the SHA-256 of `manifest.csv`. Changing any of these changes the id.
- Every training run copies that version into its `args.json` and `metrics.json`, so each checkpoint can
  be traced back to the exact processed data.

## Testing and CI

Every push and pull request runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on GitHub
Actions. The six jobs run in parallel, and the run fails if any step fails.

| Job | Checks |
|---|---|
| `backend` | `ruff`, 171 pytest tests, coverage gate of 70% on `aeroid_app` (currently 93%) |
| `frontend` | ESLint, 29 Vitest tests, production build (TypeScript + Vite, Node 22) |
| `system` | Starts the full app with `docker compose up --build --wait`, then checks `/health`, the website on `:3000` and a photo upload through `:3000/api/predict` |
| `data-pipeline` | `ruff`, 32 unit tests with coverage |
| `vertex-pipeline` | `ruff`, 31 unit tests with coverage, including the deployment gate and the new-data check |
| `model` | `ruff` (the training code has no unit tests yet) |

### Continuous deployment

[`.github/workflows/cd.yml`](.github/workflows/cd.yml) deploys every change merged into `main`. After CI
passes on `main`, it builds the app image (tagged with the commit ID), pushes it to Artifact Registry and
updates the GKE deployment with a rolling update, so the app stays online. GitHub signs in to Google Cloud
through Workload Identity Federation as `github-deployer@`, which can only push images and update the
cluster, and only runs from this repository's `main` branch may use it. No keys are stored.

### Testing strategy

| Level | What it checks | Where |
|---|---|---|
| Unit | One function or stage on its own | `src/app/tests/test_ocr.py`, `test_llm.py`, `test_pipeline.py`; `src/data_pipeline/tests/`; `vertex/tests/` |
| Integration | The FastAPI app in-process via `TestClient`: endpoints, validation, response shapes | `src/app/tests/test_api.py`, `test_contribute.py`, `test_site.py` |
| Frontend | React pages and components render and behave correctly | `src/frontend/src/test/App.test.tsx` |
| System | The running containers, end to end | `system` job in `ci.yml` |

CI runs in stub mode (no model weights or cloud credentials), so it checks how the application fits
together rather than model accuracy. Coverage per module and the list of untested functions are in
[`docs/milestone5/TEST_COVERAGE.md`](docs/milestone5/TEST_COVERAGE.md).

Run the same checks locally:

```bash
# Backend
cd src/app
uv sync --locked
uv run --locked ruff check src tests
uv run --locked --with pytest-cov pytest --cov=aeroid_app --cov-report=term --cov-fail-under=70

# Frontend (Node 22)
cd ../frontend
npm ci
npm run lint
npm test
npm run build
```

## Monitoring

- **Logs.** Every request writes one JSON line to stdout; Cloud Run forwards it to Cloud Logging as
  `jsonPayload.*`.

  ```bash
  gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="aeroid-app" AND jsonPayload.message="prediction"' \
    --limit=5 --format="table(timestamp, jsonPayload.variant, jsonPayload.confidence, jsonPayload.latency_ms)"
  ```

- **Uptime check.** `AeroID health` requests `/health` every 5 minutes and expects `"status":"ok"`.
- **Alerts.** [`monitoring/alert_policy.yaml`](monitoring/alert_policy.yaml) emails the team when the
  uptime check fails or Cloud Run returns a 5xx error.
- **Dashboards.** Request count, latency and instance count are on the Cloud Run service's Metrics tab.

## Known issues and limitations

| Area | Limitation |
|---|---|
| Classifier coverage | The ViT knows the 100 FGVC-Aircraft variants, an older dataset. Newer types such as the A350, 787 or A320neo rely on OCR, the registry and the language model |
| Training vs serving | The model was trained on bounding-box crops, but the app receives full photos. The eval transform (resize to 439 px, centre crop to 384 px) can cut off the nose and tail of wide side-on photos, so accuracy on real photos is lower than the 70.9% validation score |
| Registry | The bundled OpenSky snapshot covers registrations of known types only; other registrations are reported as not found |
| OCR | Reads a registration only when it is visible and legible; small or distant text is often missed |
| Language model | Needs Vertex AI, with a 15-second timeout and a cap of 500 calls per day. When it is unavailable or unsure, the classifier's answer is used. It must choose from the known types, so it can still pick a close but wrong one |
| CI | Runs in stub mode, so the real model, OCR engine and Gemini calls are not exercised in CI |
| Training code | `src/model` has no unit tests yet; training is validated through Vertex AI runs |
| Deployment gate | Scores the FGVC-Aircraft validation split only. It does not yet test on real field photos, where accuracy is lower |
| Model rollout | A retrained model is rolled out by setting `AEROID_MODEL_URI` on the live deployment. Re-applying `k8s/deployment.yaml` resets it to the run named in that file |

## Repository layout

```
AC215_AeroID/
├── docker-compose.yml        # default: app (:8000) + frontend (:3000); ML under profiles: [pipeline]
├── .env.example              # optional weight/threshold overrides (none needed by default)
├── Makefile                  # make up / build / run / pipeline / train / test-app / check-frontend
├── README.md
├── .github/workflows/ci.yml  # CI: backend, frontend, system, data-pipeline, vertex-pipeline, model
├── .github/workflows/cd.yml  # CD: deploy the app to GKE after CI passes on main
├── .github/workflows/retrain.yml # Retrain on new data or code, deploy only if the gate passes
├── k8s/                      # MS5: GKE Deployment + LoadBalancer Service
├── vertex/                   # train_job.yaml (MS3 Obj 1), pipeline.py + tests (MS3 Obj 3)
├── monitoring/               # Cloud Monitoring alert policy
├── docs/
│   ├── app_wireframe.md      # MS2 app wireframe and request flow
│   ├── milestone2/           # experiment log, run artifacts, screenshots
│   ├── milestone3/           # MS3 evidence: screenshots, pipeline_run.json
│   ├── milestone4/           # Deliverable 1: DESIGN.md, PDF, live screenshots
│   └── milestone5/           # test coverage report, Kubernetes scaling evidence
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
│   │   ├── tests/            # 171 pytest tests: API, pipeline, OCR, LLM, contribute, gallery, ask, play
│   │   └── src/aeroid_app/
│   │       ├── api.py                # FastAPI routes: /health, /predict, /catalog, /feedback; JSON logs
│   │       ├── model.py              # Loads the ViT (local or GCS) and predicts the top variants
│   │       ├── ocr.py                # Reads text in the photo and picks out the registration
│   │       ├── registration_types.py # Registration -> aircraft type, from a bundled OpenSky snapshot
│   │       ├── llm.py                # Gemini on Vertex AI: final verdict, prompt rules, daily call limit
│   │       ├── taxonomy.py           # 197-class aircraft taxonomy; maps subcodes (A320-214 -> A320)
│   │       ├── feedback.py           # Stores user feedback on answers
│   │       ├── ask.py                # Ask page: answers aircraft questions with the LLM
│   │       ├── gallery.py            # Gallery page: the team's labelled field photos
│   │       ├── play.py               # Play page: guess-the-aircraft rounds
│   │       ├── pipeline/             # The five stages and the orchestrator that runs them
│   │       └── contribute.py         # Contribute page: upload and label new photos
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

## Milestone history

| Milestone | Main additions |
|---|---|
| MS2 | Containerised data pipeline and model training; dataset versioning; first fine-tuning run (64.6% val mean per-class accuracy). Evidence in `docs/milestone2/` |
| MS3 | Training on Vertex AI with W&B (best 70.9%); Cloud Run deployment with a least-privilege service account; Vertex AI pipeline (preprocess → train → evaluate); Cloud Logging, uptime check and alerts; working `/predict` API. Evidence in `docs/milestone3/` |
| MS4 | React frontend container; modular five-stage pipeline (Vision, OCR, Registry, Router, Synthesis); single-command local stack; application design document; CI with lint, tests, coverage gate and a system test |
| MS5 | Kubernetes deployment on GKE with a scaling demo; CI for every container; test coverage report; known issues documented |

## AI disclaimer

Code in this repository was developed with AI assistance (Claude and Codex) and reviewed by the team.
