# Milestone 3 — Objective 3: Vertex AI Pipeline

Jeff owns the GCS preprocessing integration and the automated
**preprocess → train → evaluate** workflow. Sunny's existing model image provides
training and evaluation. The app, Cloud Run deployment, and monitoring are separate
team deliverables.

## Run the workflow

From the repository root:

```bash
gcloud auth login --update-adc
gcloud config set project ac215-aeroid
make test-pipeline
make vertex-pipeline-compile
```

Publish the preprocessing code using an unused image tag:

```bash
make gcp-build-data-pipeline DATA_PIPELINE_TAG=v3   # after any src/data_pipeline change; tag must be unused
```

With the runtime permissions below in place (one T4 is shared with `make vertex-train`,
so run one GPU job at a time):

```bash
make vertex-pipeline DATA_PIPELINE_TAG=v2
```

The command waits for completion. Each submission gets a unique run name unless
`PIPELINE_RUN` is provided, and an existing run prefix is rejected. Training is
fixed at one epoch; all three jobs have bounded timeouts. Pipeline caching is
disabled because the containers exchange files through GCS. Vertex's submission
preflight validations are enabled to catch runtime configuration problems early.

| Step | Container | Machine | Output |
|---|---|---|---|
| Preprocess | `data-pipeline:v2` | CPU | `processed/`, including manifest and dataset version |
| Train | `model-gpu:v4` | `n1-standard-8`, one T4 | `runs/<name>/` checkpoint, metrics, class order, W&B reference |
| Evaluate | `model-gpu:v4`, `aeroid-model-eval` | `n1-standard-8`, one T4 | `runs/<name>/eval.json` and W&B evaluation metrics |

All jobs run in `us-central1` as
`aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com`. Training and evaluation read
`projects/ac215-aeroid/secrets/wandb-api-key` through Secret Manager. The pipeline
root is `gs://ac215-aeroid-data/pipeline-root/`.

## Runtime permissions

Granted on November 11, 2026 to `aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com`
(the pipeline's runtime identity), in addition to its existing `storage.objectAdmin` on
the bucket and `secretmanager.secretAccessor` on `wandb-api-key`:

| Grant | Scope | Why |
|---|---|---|
| `roles/aiplatform.user` | project | create custom jobs, write pipeline lineage to the metadata store |
| custom role `aeroidPipelineRunner` | project | narrow custom-job / metadata-store permissions (superseded by the above, kept for documentation) |
| `roles/storage.legacyBucketReader` | bucket | Vertex validates the pipeline-root bucket at submission |
| `roles/iam.serviceAccountUser` on itself | service account | the pipeline launches each step as the same identity |
| `roles/iam.serviceAccountTokenCreator` for `service-327757858675@gcp-sa-aiplatform.iam.gserviceaccount.com` | service account | the Vertex service agent mints tokens for the pipeline identity; without it submission fails with "Failed to create pipeline job" |

The commands are the `gcloud ... add-iam-policy-binding` equivalents of the table; no
Owner/Editor grant or service-account key is involved.

## Evidence

- Unit tests: 21 (data pipeline) + 16 (pipeline), both packages pass Ruff; `make vertex-pipeline-compile` succeeds.
- Preprocessing image `data-pipeline:v2` built on Cloud Build (v1 lacked archive extraction; see below).
- **Successful run** `pipeline-demo-20261111-200929-16424bc7`, submitted 20:09 UTC, succeeded 20:25 UTC
  (16 minutes): [`pipeline_run.json`](pipeline_run.json) is the submission record,
  [`vertex_pipeline.png`](vertex_pipeline.png) the console DAG with all three steps green.
  Outputs in `gs://ac215-aeroid-data/runs/pipeline-demo-20261111-200929-16424bc7/`:
  `args.json`, `classes.json`, `metrics.json`, `best.pt`, `wandb.json`, `eval.json`.
  One epoch reaches 15.5% val / 16.3% test mean per-class accuracy, as expected for a demo.
- Earlier attempts: the first submission failed before any step for the missing
  `serviceAccountTokenCreator` grant; the second failed in preprocess because the bucket's `raw/`
  holds the tar.gz, not the extracted tree. Both fixes are in this branch.

## Implementation notes

- Evaluation runs on the same T4 machine as training: a CPU evaluation of 6,666 images at
  384 px took 20–40 minutes, a T4 takes about 2.
- The GCS transfer helpers are adapted from `src/model/src/aeroid_model/gcs.py`.
  This small duplication keeps the data container independent of PyTorch and the
  model package, and should be noted in the PR.
- The raw `INGEST.json` checksum and processed manifest remain inputs to the
  existing dataset version calculation.
- The processed prefix is shared. Run preprocessing serially and avoid modifying
  it while another training job is reading it. Uploading the version file last
  does not make a multi-object GCS update an atomic dataset snapshot.
- Use a new data image tag after source changes. The build target rejects tags
  already present in Artifact Registry.
- The older `make vertex-train RUN=...` target only changes a display name; its
  YAML hard-codes 30 epochs and the existing best-model run name. Use the new
  `make vertex-pipeline` target for the one-epoch demo.
