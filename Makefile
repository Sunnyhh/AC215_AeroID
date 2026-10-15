# AeroID convenience targets. All run from the repository root.
.PHONY: help build run pipeline train app logs evidence clean-processed

help:
	@echo "make build      build all container images"
	@echo "make run        end-to-end: ingest -> preprocess -> 1-epoch smoke training (LIMIT=64)"
	@echo "make pipeline   run only the data pipeline container"
	@echo "make train      full baseline training in the model container (EPOCHS=30 LIMIT=0)"
	@echo "make app        run the application container"
	@echo "make logs       show logs from the last compose run"
	@echo "make evidence   copy logs and output artifacts of the last run into docs/milestone2/"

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
