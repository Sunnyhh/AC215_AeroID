# AeroID convenience targets. All run from the repository root.
.PHONY: help build run pipeline train app logs evidence clean-processed \
        gcp-build-model-gpu vertex-train vertex-jobs vertex-logs vertex-eval

# ---- GCP settings (override on the command line: make vertex-train TAG=v3) ----
PROJECT ?= ac215-aeroid
REGION  ?= us-central1
BUCKET  ?= gs://ac215-aeroid-data
REPO    ?= $(REGION)-docker.pkg.dev/$(PROJECT)/aeroid
TAG     ?= v4
RUN     ?= vit-s16-squash-strong-e15

help:
	@echo "Local (docker compose):"
	@echo "  make build      build all container images"
	@echo "  make run        end-to-end: ingest -> preprocess -> 1-epoch smoke training (LIMIT=64)"
	@echo "  make pipeline   run only the data pipeline container"
	@echo "  make train      full baseline training in the model container (EPOCHS=30 LIMIT=0)"
	@echo "  make app        run the application container"
	@echo "  make logs       show logs from the last compose run"
	@echo "  make evidence   copy logs and output artifacts of the last run into docs/milestone2/"
	@echo "Cloud (GCP project $(PROJECT), region $(REGION)):"
	@echo "  make gcp-build-model-gpu  build the CUDA training image on Cloud Build -> $(REPO)/model-gpu:$(TAG)"
	@echo "  make vertex-train         submit vertex/train_job.yaml as a Vertex AI custom job"
	@echo "  make vertex-jobs          list recent Vertex AI custom jobs"
	@echo "  make vertex-logs JOB=<id> stream a job's logs"
	@echo "  make vertex-eval          score $(BUCKET)/runs/$(RUN) on val and test, attach to its W&B run"

# ---- Local ----
build:
	docker compose --profile app build

run:
	docker compose up --build --abort-on-container-failure

pipeline:
	docker compose up --build data-pipeline

train:
	EPOCHS=$${EPOCHS:-30} LIMIT=$${LIMIT:-0} BATCH_SIZE=$${BATCH_SIZE:-32} docker compose up --build model

app:
	docker compose --profile app up --build app

logs:
	docker compose logs --no-color --timestamps

evidence:
	mkdir -p docs/milestone2
	docker compose logs --no-color --timestamps > docs/milestone2/pipeline_run.log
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
