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
make gcp-build-data-pipeline DATA_PIPELINE_TAG=v1
```

After the group has coordinated GPU spending and Sunny has confirmed the runtime
permissions below:

```bash
make vertex-pipeline DATA_PIPELINE_TAG=v1
```

The command waits for completion. Each submission gets a unique run name unless
`PIPELINE_RUN` is provided, and an existing run prefix is rejected. Training is
fixed at one epoch; all three jobs have bounded timeouts. Pipeline caching is
disabled because the containers exchange files through GCS. Vertex's submission
preflight validations are enabled to catch runtime configuration problems early.

| Step | Container | Machine | Output |
|---|---|---|---|
| Preprocess | `data-pipeline:v1` | CPU | `processed/`, including manifest and dataset version |
| Train | `model-gpu:v4` | `n1-standard-8`, one T4 | `runs/<name>/` checkpoint, metrics, class order, W&B reference |
| Evaluate | `model-gpu:v4`, `aeroid-model-eval` | `n1-standard-4`, no GPU | `runs/<name>/eval.json` and W&B evaluation metrics |

All jobs run in `us-central1` as
`aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com`. Training and evaluation read
`projects/ac215-aeroid/secrets/wandb-api-key` through Secret Manager. The pipeline
root is `gs://ac215-aeroid-data/pipeline-root/`.

## Runtime permissions

Read-only checks on November 11, 2026 confirmed that Jeff's school account can read
the dataset, submit Cloud Builds and Vertex jobs, and act as the runtime service
account. The existing Cloud Build execution identity can publish images and write
logs. `model-gpu:v4` exists, and `raw/INGEST.json` retains the verified archive checksum.

The runtime service account currently has bucket object access and W&B secret access.
No project-level Vertex role or self-`actAs` grant is visible in the policies Jeff can
read. Its bucket role also does not provide `storage.buckets.get`. The parent folder's
IAM policy is not readable by Jeff, so inherited grants could already supply these
permissions. Sunny should confirm the effective permissions before the first run.

Google's [pipeline setup guide](https://cloud.google.com/vertex-ai/docs/pipelines/configure-project)
specifies metadata-store and bucket permissions. The
[custom-job component](https://google-cloud-pipeline-components.readthedocs.io/en/google-cloud-pipeline-components-2.22.0/api/v1/custom_job.html)
also requires the pipeline identity to act as the training/evaluation identity.

If those permissions are not inherited, Sunny can review and apply these scoped
grants. These are instructions, not commands executed by the implementation:

```bash
gcloud iam roles create aeroidPipelineRunner \
  --project=ac215-aeroid \
  --title="AeroID pipeline runner" \
  --permissions=aiplatform.metadataStores.get,aiplatform.metadataStores.create,aiplatform.customJobs.create,aiplatform.customJobs.get,aiplatform.customJobs.cancel \
  --stage=GA

gcloud projects add-iam-policy-binding ac215-aeroid \
  --member=serviceAccount:aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com \
  --role=projects/ac215-aeroid/roles/aeroidPipelineRunner

gcloud storage buckets add-iam-policy-binding gs://ac215-aeroid-data \
  --member=serviceAccount:aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com \
  --role=roles/storage.legacyBucketReader

gcloud iam service-accounts add-iam-policy-binding \
  aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com \
  --project=ac215-aeroid \
  --member=serviceAccount:aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com \
  --role=roles/iam.serviceAccountUser
```

If the custom role already exists, inspect it and update it rather than trying to
create it again. No Owner/Editor grant or service-account key is needed for this setup.

## Evidence

Local validation: 36 tests passed, both packages passed Ruff, and the actual KFP
pipeline compiled successfully. The preprocessing image was built and its CLI
smoke test passed in
[Cloud Build](https://console.cloud.google.com/cloud-build/builds;region=us-central1/13730c7e-672b-4fe0-a7e2-cab2e2d01545?project=ac215-aeroid).
The published image is `us-central1-docker.pkg.dev/ac215-aeroid/aeroid/data-pipeline:v1`,
digest `sha256:574f2327645fd592af13ac0c620679c2b6d60165cb05d3858519e02c36990fc3`.
See [the build record](cloudbuild_data_pipeline.json).

An actual successful cloud run is required before claiming Objective 3 is complete.
Compilation and unit tests validate the code but do not demonstrate a successful
Vertex execution.

After a successful run:

1. Open its console URL and expand the three-step DAG. Save the screenshot as
   `docs/milestone3/vertex_pipeline.png` with the run's successful status visible.
2. Retain the submission record (`pipeline_run.json`) with the run resource name,
   configuration, and final state.
3. Confirm `runs/<name>/` contains `args.json`, `classes.json`, `metrics.json`,
   `best.pt`, `wandb.json`, and `eval.json`; link its W&B run in the PR.

The screenshot is intentionally absent until a real successful run is captured.

## Implementation notes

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
