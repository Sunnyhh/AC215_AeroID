# AeroID convenience targets. All run from the repository root.
.PHONY: help build up app run pipeline train logs evidence clean-processed \
        gcp-build-model-gpu vertex-train vertex-jobs vertex-logs vertex-eval \
        gcp-build-data-pipeline vertex-pipeline vertex-pipeline-compile test-pipeline \
        convert-2026 test-app lint-app test-frontend check-frontend contributor contribute-passcode

# ---- GCP settings (override on the command line: make vertex-train TAG=v3) ----
PROJECT ?= ac215-aeroid
REGION  ?= us-central1
BUCKET  ?= gs://ac215-aeroid-data
REPO    ?= $(REGION)-docker.pkg.dev/$(PROJECT)/aeroid
TAG     ?= v4
RUN     ?= vit-s16-squash-strong-e15
UV      ?= uv

# The pipeline demo has its own run name; never inherit the training recipe's RUN.
DATA_PIPELINE_TAG ?= v1
DATA_PIPELINE_IMAGE = $(REPO)/data-pipeline:$(DATA_PIPELINE_TAG)
PIPELINE_RUN ?=
PIPELINE_ROOT ?= $(BUCKET)/pipeline-root
PIPELINE_SERVICE_ACCOUNT ?= aeroid-vertex@$(PROJECT).iam.gserviceaccount.com
PIPELINE_ARGS = --project "$(PROJECT)" --region "$(REGION)" --bucket "$(BUCKET)" \
  --pipeline-root "$(PIPELINE_ROOT)" --service-account "$(PIPELINE_SERVICE_ACCOUNT)" \
  --data-image "$(DATA_PIPELINE_IMAGE)" --model-image "$(REPO)/model-gpu:$(TAG)" \
  $(if $(strip $(PIPELINE_RUN)),--run-name "$(PIPELINE_RUN)",)

help:
	@echo "Local application (docker compose):"
	@echo "  make up         start frontend (:3000) + backend API (:8000) with one command"
	@echo "  make app        alias for make up"
	@echo "  make build      build all container images (frontend, app, data-pipeline, model)"
	@echo "Local ML pipeline (docker compose --profile pipeline):"
	@echo "  make run        end-to-end: ingest -> preprocess -> 1-epoch smoke training (LIMIT=64)"
	@echo "  make pipeline   run only the data pipeline container"
	@echo "  make train      full baseline training in the model container (EPOCHS=30 LIMIT=0)"
	@echo "Contribute & tests:"
	@echo "  make convert-2026  build the FGVC-style dataset from photos uploaded at /contribute"
	@echo "  make contribute-passcode      set a new shared passcode for /contribute and print it once"
	@echo "  make contributor NAME=<name>  put a name on the /contribute contributor list"
	@echo "  make test-app        run backend pytest suite"
	@echo "  make lint-app        run backend ruff linter"
	@echo "  make check-frontend  run frontend typecheck, ESLint, Vitest, and production build"
	@echo "  make logs            show logs from the compose stack"
	@echo "  make evidence        copy logs and output artifacts of the last run into docs/milestone2/"
	@echo "Cloud (GCP project $(PROJECT), region $(REGION)):"
	@echo "  make gcp-build-model-gpu  build the CUDA training image on Cloud Build -> $(REPO)/model-gpu:$(TAG)"
	@echo "  make vertex-train         submit vertex/train_job.yaml as a Vertex AI custom job"
	@echo "  make vertex-jobs          list recent Vertex AI custom jobs"
	@echo "  make vertex-logs JOB=<id> stream a job's logs"
	@echo "  make vertex-eval          score $(BUCKET)/runs/$(RUN) on val and test, attach to its W&B run"
	@echo "  make gcp-build-data-pipeline  build/push $(DATA_PIPELINE_IMAGE), refusing an existing tag"
	@echo "  make vertex-pipeline-compile compile the three-step demo locally (no cloud calls)"
	@echo "  make vertex-pipeline         submit and wait for preprocess -> 1-epoch train -> eval"
	@echo "  make test-pipeline           run data/pipeline tests and lint without cloud calls"

# ---- Local Application ----
build:
	docker compose --profile pipeline build

up:
	docker compose up --build

app: up

# ---- Local ML Pipeline ----
run:
	docker compose --profile pipeline up --build --abort-on-container-failure data-pipeline model

pipeline:
	docker compose --profile pipeline up --build data-pipeline

train:
	EPOCHS=$${EPOCHS:-30} LIMIT=$${LIMIT:-0} BATCH_SIZE=$${BATCH_SIZE:-32} docker compose --profile pipeline up --build model

# Contributed photos (data/aeroid_2026/uploads) -> data/aeroid_2026/v1 in the FGVC-Aircraft layout.
convert-2026:
	$(UV) run --project src/data_pipeline --locked aeroid-data-pipeline convert-2026

# Add ARGS=--choose to type your own passcode instead of getting a random one.
contribute-passcode:
	$(UV) run --project src/app --locked aeroid-contributors passcode $(ARGS)

contributor:
	@test -n "$(NAME)" || { echo "usage: make contributor NAME=<name>"; exit 1; }
	$(UV) run --project src/app --locked aeroid-contributors add "$(NAME)"

test-app:
	$(UV) run --directory src/app --locked pytest

lint-app:
	$(UV) run --directory src/app --locked ruff check src tests

test-frontend:
	cd src/frontend && npm test

check-frontend:
	cd src/frontend && npm run typecheck && npm run lint && npm test && npm run build

logs:
	docker compose logs --no-color --timestamps

evidence:
	mkdir -p docs/milestone2
	docker compose --profile pipeline logs --no-color --timestamps > docs/milestone2/pipeline_run.log
	cp data/raw/INGEST.json data/processed/DATASET_VERSION.json docs/milestone2/
	head -n 11 data/processed/manifest.csv > docs/milestone2/manifest_head.csv
	run=$$(ls -td data/runs/*/ | head -n 1); cp $$run/args.json $$run/metrics.json docs/milestone2/
	@echo "evidence written to docs/milestone2/"

clean-processed:
	rm -rf data/processed

# ---- Cloud ----
# Builds on an x86 Cloud Build worker in-region, so no emulation on Apple Silicon
# and no multi-GB upload from a laptop. Takes 10-15 minutes.
gcp-build-model-gpu:
	gcloud builds submit src/model --config src/model/cloudbuild.yaml --region=$(REGION) \
	  --substitutions _IMAGE=$(REPO)/model-gpu:$(TAG),_TORCH_EXTRA=cu126

vertex-train:
	gcloud ai custom-jobs create --region=$(REGION) --display-name=aeroid-$(RUN) \
	  --config=vertex/train_job.yaml

vertex-jobs:
	gcloud ai custom-jobs list --region=$(REGION) --limit=10 \
	  --format="table(name.basename(),displayName,state,createTime.date(),endTime.date())"

vertex-logs:
	gcloud ai custom-jobs stream-logs $(JOB) --region=$(REGION)

# Runs on the laptop (CPU/MPS is fine for scoring 6.7k images) against the bucket.
vertex-eval:
	cd src/model && ~/.local/bin/uv run aeroid-model-eval --run-dir $(BUCKET)/runs/$(RUN) --wandb

# List first so a reused tag or a permissions/network error cannot silently rebuild it.
# Cloud Build uses its standard small worker; no local Docker daemon is required.
gcp-build-data-pipeline:
	@test "$(REGION)" = us-central1 || { echo "AeroID builds must use us-central1"; exit 1; }
	@set -e; task_inventory=$$(mktemp); trap 'rm -f "$$task_inventory"' EXIT; \
	  gcloud artifacts docker images list "$(REPO)" --project="$(PROJECT)" --include-tags \
	    --filter='package="$(REPO)/data-pipeline"' --format=json --quiet > "$$task_inventory"; \
	  python3 -c 'import json,sys; rows=json.load(open(sys.argv[1])); exists=any(sys.argv[2] in r.get("tags", []) for r in rows); sys.exit("Image tag already exists; increment DATA_PIPELINE_TAG before rebuilding." if exists else 0)' \
	    "$$task_inventory" "$(DATA_PIPELINE_TAG)"; \
	  gcloud builds submit src/data_pipeline --project="$(PROJECT)" --region="$(REGION)" \
	    --config=src/data_pipeline/cloudbuild.yaml --substitutions="_IMAGE=$(DATA_PIPELINE_IMAGE)" --quiet

vertex-pipeline-compile:
	$(UV) run --project vertex --locked python vertex/pipeline.py --compile-only $(PIPELINE_ARGS)

# Coordinate GPU spending with the team before invoking this target.
vertex-pipeline:
	$(UV) run --project vertex --locked python vertex/pipeline.py $(PIPELINE_ARGS)

test-pipeline:
	$(UV) run --project src/data_pipeline --locked pytest src/data_pipeline/tests
	$(UV) run --project vertex --locked pytest vertex/tests
	$(UV) run --directory src/data_pipeline --locked ruff check src tests
	$(UV) run --directory vertex --locked ruff check .
