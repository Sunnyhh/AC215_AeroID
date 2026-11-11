# AeroID
> **Harvard AC 215**: Tool-Augmented Aircraft Identification  
> **Team #100**: Allen Xu, Jeff Dai, Saurabh Saugar, Sunny Li

AeroID identifies aircraft variants (for example *Boeing 737-800* vs *737-900*) from photographs. The
Milestone 2 pipeline ingests the FGVC-Aircraft dataset, preprocesses and versions it, and fine-tunes a
pretrained Vision Transformer as the baseline model. Every stage runs in its own Docker container and the
whole pipeline runs with a single command.

## Setup

All work for the current milestone happens through PRs into `milestone3`. Leave `main` untouched until the milestone is submitted.

### 1. Prerequisites

- Git
- [Docker Desktop](https://docs.docker.com/get-docker/) (or Docker Engine with the Compose plugin on a VM)
- [uv](https://docs.astral.sh/uv/) 0.12 or newer, only if you want to run code outside Docker
  (`curl -LsSf https://astral.sh/uv/install.sh | sh`, or `brew install uv`)
- Python 3.11 (uv installs it automatically if missing)

Check `uv --version`. If you have Anaconda, its own older `uv` may shadow the new one; put
`~/.local/bin` (or Homebrew's bin) before `anaconda3/bin` in your `PATH`.

### 2. Clone and switch branch

```bash
git clone git@github.com:sunnyhh/AC215_AeroID.git
cd AC215_AeroID
git switch milestone3
```

### 3. Get the FGVC-Aircraft archive

The dataset (2.75 GB) is not stored in git. Put the archive `fgvc-aircraft-2013b.tar.gz` at
`data/archive/fgvc-aircraft-2013b.tar.gz`, either:

- **From our GCS bucket (team members):** extracted data is available under
  `gs://ac215-aeroid-data/raw/` and the processed dataset under `processed/`.
  The [Vertex pipeline](#vertex-ai-pipeline-milestone-3-objective-3) reads these directly.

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

### 4. Run the pipeline

```bash
make run          # or: docker compose up --build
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

One command builds the images and runs the three stages in order:

```bash
make run          # = docker compose up --build --abort-on-container-failure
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
make app                                   # web app at http://localhost:8000 (predict endpoint is a stub until MS3)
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

For Objective 3, the data pipeline now stages raw data from GCS and publishes the
processed dataset with its existing `DATASET_VERSION.json`. A Kubeflow Pipelines v2
workflow runs preprocessing, Sunny's existing training image, and evaluation as
three ordered Vertex AI custom jobs. The demo trains for one epoch and writes to
a new run folder. [Milestone 3 evidence and prerequisites](docs/milestone3/README.md)
distinguish local validation from an actual successful cloud run.

## Vertex AI Pipeline (Milestone 3, Objective 3)

```mermaid
flowchart LR
    raw["GCS raw/ + INGEST.json"] --> pre["Preprocess · CPU"]
    pre --> processed["GCS processed/ + DATASET_VERSION.json"]
    processed --> train["Train · T4 · 1 epoch"]
    train --> run["GCS runs/unique-name/ · checkpoint + metrics"]
    run --> eval["Evaluate · CPU"]
    eval --> results["eval.json + W&B results"]
```

The pipeline is defined in [vertex/pipeline.py](vertex/pipeline.py). Both training
and evaluation use `model-gpu:v4`; evaluation overrides the container entrypoint
with `aeroid-model-eval` and requests no GPU. All steps run in `us-central1` as
`aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com`. W&B credentials come from
Secret Manager in the training and evaluation containers.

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
make gcp-build-data-pipeline DATA_PIPELINE_TAG=v1
```

After coordinating the one-epoch GPU demo with Sunny/the group and confirming the
[runtime IAM prerequisites](docs/milestone3/README.md#runtime-permissions), submit
and wait for completion:

```bash
make vertex-pipeline DATA_PIPELINE_TAG=v1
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
├── docker-compose.yml        # the end-to-end pipeline (data-pipeline -> model; app behind a profile)
├── Makefile                  # make run / pipeline / train / app / logs / evidence
├── README.md
├── vertex/                   # KFP pipeline, submission CLI, locked dependencies, tests
├── docs/
│   ├── app_wireframe.md      # app screens and request flow
│   ├── milestone2/           # experiment log, run artifacts, screenshots
│   └── milestone3/           # cloud build record, runtime IAM, pipeline evidence
├── notebooks/
│   ├── 01_fgvc_aircraft_exploration.ipynb   # dataset exploration and validation
│   └── 02_vit_finetune.ipynb                # fine-tuning scratch work (now in src/model)
├── src/
│   ├── data_pipeline/        # container 1: ingest + preprocess
│   │   ├── Dockerfile
│   │   ├── pyproject.toml, uv.lock
│   │   └── src/aeroid_data_pipeline/
│   │       ├── cli.py        # aeroid-data-pipeline {ingest|preprocess|run}
│   │       ├── ingest.py     # verify MD5, extract archive, write INGEST.json
│   │       ├── preprocess.py # validate labels, crop + resize, manifest, DATASET_VERSION.json
│   │       └── common.py
│   ├── model/                # container 2: baseline model training
│   │   ├── Dockerfile
│   │   ├── pyproject.toml, uv.lock
│   │   └── src/aeroid_model/
│   │       ├── data.py       # torchvision transforms
│   │       └── train.py      # aeroid-model: ViT fine-tuning, writes metrics + best.pt
│   └── app/                  # container 3: FastAPI backend + upload page (stub predictions until MS3)
│       ├── Dockerfile
│       ├── pyproject.toml, uv.lock
│       ├── tests/            # pytest: routes and response contract
│       └── src/aeroid_app/
│           ├── api.py        # /predict, /health, serves the page
│           └── static/index.html
└── data/                     # gitignored
    ├── archive/              # fgvc-aircraft-2013b.tar.gz
    ├── raw/                  # extracted dataset + INGEST.json
    ├── processed/            # resized images, manifest.csv, DATASET_VERSION.json
    └── runs/                 # one directory per training run
```

## AI Disclaimer
Code in this repository was developed with AI assistance (Claude and Codex) and reviewed by the team.
