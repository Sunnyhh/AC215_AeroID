# AeroID data pipeline

The `aeroid-data-pipeline` CLI ingests FGVC-Aircraft, removes the 20-pixel copyright
footer, resizes images, and writes annotations, `manifest.csv`, and
`DATASET_VERSION.json`. Training consumes the resulting torchvision-compatible
directory. The content-derived dataset version is unchanged by cloud transport.

## Local development

```bash
cd src/data_pipeline
uv sync --locked
uv run aeroid-data-pipeline --data-dir ../../data run --download
uv run pytest
uv run ruff check .
```

`--data-dir` is the **root containing `raw/`, `processed/`, and `archive/`**. It is
not the `processed/` directory passed to the model. Set it before the subcommand.
The existing local `ingest`, `preprocess`, and `run` commands remain available.
Local cached images are regenerated if preprocessing settings change or a prior
run did not finish. `--force` also requests regeneration.

## GCS preprocessing

Use Application Default Credentials locally (`gcloud auth application-default
login`), or the attached service account on Vertex AI. Credentials are never part
of the image. The identity needs to list/read raw objects and write processed
objects in the chosen bucket.

```bash
uv run aeroid-data-pipeline \
  --data-dir gs://ac215-aeroid-data \
  --cache-dir /tmp/aeroid-data \
  preprocess --workers 4
```

This command:

1. Copies `<root>/raw/` into a local cache, including `INGEST.json`. Missing
   provenance metadata is an error, because it would change the dataset version.
2. Runs the existing preprocessing function with the same defaults: shortest side
   320 pixels, JPEG quality 90, and footer removal. Cloud processing regenerates
   images to reflect any changes in the raw objects.
3. Uploads `<root>/processed/`, with `DATASET_VERSION.json` uploaded only after all
   images, annotations, and the manifest succeed.

Downloads are cached by GCS object generation and size. A changed object is
downloaded even when its size is unchanged. Downloads use temporary files and an
atomic rename, so an interrupted copy does not replace a complete cached file.
Different GCS roots use different cache subdirectories. Do not run concurrent
processes against the same cache directory or processed destination.

Publishing the version marker last is **not** a multi-object transaction: a failed
upload can leave some new files alongside an older marker. The Vertex pipeline
orders training after successful preprocessing; independent consumers must also
wait for completion. To isolate experiments, use a separate GCS root with its own
`raw/` and `processed/` prefixes.

For an existing cloud `raw/` prefix, `run` stages raw data and then preprocesses;
`ingest` only stages it. `--force` refreshes the raw cache. If the remote `raw/`
prefix is empty, `run --download` or `ingest --archive /path/to/archive.tar.gz`
bootstraps it through checksum-verified ingestion, then uploads `raw/` with
`INGEST.json` last. `--archive` and `--download` only apply to this bootstrap case.

| Environment variable | Purpose |
|---|---|
| `AEROID_DATA_DIR` | Default local data root or `gs://bucket/prefix` |
| `AEROID_CACHE_DIR` | Default local GCS cache; otherwise `/tmp/aeroid-data` on Linux |

## AeroID 2026 dataset

`convert-2026` turns the photos uploaded through the app's `/contribute` page into a dataset
with the same layout and label files as FGVC-Aircraft:

```bash
make convert-2026                                                # data/aeroid_2026/uploads -> data/aeroid_2026/v1
uv run aeroid-data-pipeline --data-dir gs://ac215-aeroid-data convert-2026   # same, in the bucket
```

Output under `data/aeroid_2026/v1/`:

| File | Line format |
|---|---|
| `fgvc-aircraft-2013b/data/images/<image_id>.jpg` | the photo |
| `…/images_test.txt` | `<image_id>` |
| `…/images_variant_test.txt`, `images_family_test.txt`, `images_manufacturer_test.txt` | `<image_id> <label>`, as in FGVC |
| `…/images_box.txt` | `<image_id> xmin ymin xmax ymax` (the whole frame for now) |
| `…/variants.txt`, `families.txt`, `manufacturers.txt` | FGVC's class lists, unchanged |
| `…/images_registration_test.txt` | `<image_id> <registration>` (not part of FGVC) |
| `…/variants_2026.txt`, `images_variant_2026.txt` | FGVC's variants plus the extra types, and each photo's exact type (not part of FGVC) |
| `manifest.csv` | the FGVC manifest columns plus registration, legibility, photographer |
| `DATASET_VERSION.json` | version id derived from the manifest |

`torchvision.datasets.FGVCAircraft(root="data/aeroid_2026/v1", split="test")` reads it directly, which
is why the folder keeps the name `fgvc-aircraft-2013b`. Nothing is training data yet; each
photo's `split` in `manifest.csv` says how it can be used:

| Split | Which photos | In the FGVC-style files |
|-------|--------------|-------------------------|
| `test` | An FGVC variant, or a finer type that falls under one (777-300ER, 777-200LR) | Yes, under the FGVC name (`fgvc_variant`, such as 777-300), so the current 100-class model can be scored |
| `new` | A type FGVC has no class for (787-9, A350-900, 737 MAX 8) | No |
| `other` | Typed in by hand as "other" | No |

The extra types are listed in `extra_classes.json`, which must stay identical to the copy in
`src/app/src/aeroid_app/` (a test checks this). `images_variant_2026.txt` keeps the exact type
of every `test` and `new` photo, the label set for retraining beyond FGVC's 100 classes.
`new` and `other` photos are still copied and listed in `manifest.csv` and the registration
file. The command stops with
a list of problems if a record has an unknown variant, a malformed registration, a missing
image, or one registration labelled as two different aircraft.

## Container build

From the repository root:

```bash
make gcp-build-data-pipeline DATA_PIPELINE_TAG=v1
```

`cloudbuild.yaml` builds in Cloud Build and pushes the `_IMAGE` substitution to
Artifact Registry. Use a new tag for every code change. The data image has no
PyTorch dependency. `gcs.py` intentionally adapts the small transfer helpers from
`src/model/src/aeroid_model/gcs.py` so these independently built components do not
need to install one another.

The tests use fake storage clients and a tiny synthetic image; they do not call
Google Cloud or download the dataset. They exercise transport failures, changed
objects, provenance handling, upload ordering, and preprocessing cache changes.
