"""AeroID's one-epoch Vertex AI Pipeline: preprocess -> train -> evaluate.

Compile without cloud calls:
    uv run --project vertex python vertex/pipeline.py --compile-only
Submit and wait (after coordinating the GPU run with the team):
    uv run --project vertex python vertex/pipeline.py

The model image and training/evaluation commands are Sunny's existing interface.
The Google Cloud component wrapper gives each container an explicit machine and
runtime identity: https://google-cloud-pipeline-components.readthedocs.io/en/
latest/api/v1/custom_job.html
"""

import argparse
import hashlib
import json
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from google.cloud import aiplatform, storage
from google_cloud_pipeline_components.v1.custom_job import (
    create_custom_training_job_from_component,
)
from kfp import compiler, dsl

REGION = "us-central1"
ROOT = Path(__file__).resolve().parent.parent


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def unique_run_name() -> str:
    date = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    return f"pipeline-demo-{date}-{uuid.uuid4().hex[:8]}"


def split_gcs_uri(uri: str) -> tuple[str, str]:
    parsed = urlsplit(uri)
    parts = parsed.path.strip("/").split("/")
    if (parsed.scheme != "gs" or not parsed.netloc or parsed.query or parsed.fragment
            or "@" in parsed.netloc or ":" in parsed.netloc
            or any(part in (".", "..") for part in parts)):
        raise ValueError(f"Expected a gs://bucket[/prefix] URI, got {uri!r}")
    return parsed.netloc, parsed.path.strip("/")


@dataclass(frozen=True)
class Config:
    project: str
    region: str
    data_root: str
    pipeline_root: str
    data_image: str
    model_image: str
    service_account: str
    run_name: str

    def validate(self) -> None:
        if self.region != REGION:
            raise ValueError("AeroID's organization policy permits only us-central1")
        split_gcs_uri(self.data_root)
        split_gcs_uri(self.pipeline_root)
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", self.run_name):
            raise ValueError("run-name must be 1-63 lowercase letters, digits, or hyphens; "
                             "start with a letter")
        if not self.project or not self.service_account.endswith(".iam.gserviceaccount.com"):
            raise ValueError("An explicit project and runtime service account are required")

    @property
    def run_uri(self) -> str:
        return f"{self.data_root}/runs/{self.run_name}"


def build_pipeline(config: Config):
    """Create three container components, each run as a bounded Vertex CustomJob."""
    config.validate()

    @dsl.container_component
    def preprocess(data_root: str):
        return dsl.ContainerSpec(
            image=config.data_image,
            command=["aeroid-data-pipeline"],
            args=["--data-dir", data_root, "preprocess", "--workers", "4"],
        )

    @dsl.container_component
    def train(processed_uri: str, runs_root: str, run_name: str):
        return dsl.ContainerSpec(
            image=config.model_image,
            command=["aeroid-model"],
            args=[
                "--require-cuda",
                "--data-dir", processed_uri,
                "--out-dir", runs_root,
                "--run-name", run_name,
                "--model", "vit_small_patch16_384.augreg_in21k_ft_in1k",
                "--img-size", "384", "--crop-to-box",
                "--epochs", "1", "--batch-size", "32", "--workers", "8",
                "--eval-mode", "crop", "--augment", "strong", "--wandb",
            ],
        )

    @dsl.container_component
    def evaluate(run_uri: str):
        return dsl.ContainerSpec(
            image=config.model_image,
            command=["aeroid-model-eval"],
            args=[
                "--run-dir", run_uri,
                "--workers", "8", "--wandb",
            ],
        )

    wandb_env = [
        {"name": "WANDB_SECRET", "value": f"projects/{config.project}/secrets/wandb-api-key"},
        {"name": "WANDB_ENTITY", "value": "sunny_li-harvard-university"},
        {"name": "WANDB_PROJECT", "value": "aeroid"},
    ]
    common = {
        "replica_count": 1,
        "boot_disk_type": "pd-ssd",
        "boot_disk_size_gb": 100,
        "service_account": config.service_account,
    }
    preprocess_job = create_custom_training_job_from_component(
        preprocess, display_name="aeroid-preprocess", machine_type="n1-standard-4",
        timeout="3600s", accelerator_count=0, **common,
    )
    train_job = create_custom_training_job_from_component(
        train, display_name="aeroid-train-demo", machine_type="n1-standard-8",
        accelerator_type="NVIDIA_TESLA_T4", accelerator_count=1, timeout="18000s",
        env=wandb_env, **common,
    )
    eval_job = create_custom_training_job_from_component(
        evaluate, display_name="aeroid-evaluate", machine_type="n1-standard-8",
        accelerator_type="NVIDIA_TESLA_T4", accelerator_count=1, timeout="18000s",
        env=wandb_env, **common,
    )

    @dsl.pipeline(name="aeroid-ms3", description="Preprocess, train one epoch, evaluate")
    def aeroid_pipeline(project: str, data_root: str, processed_uri: str,
                        runs_root: str, run_uri: str, run_name: str):
        pre = preprocess_job(project=project, location=config.region, data_root=data_root)
        pre.set_display_name("Preprocess").set_caching_options(False)
        training = train_job(project=project, location=config.region,
                             processed_uri=processed_uri, runs_root=runs_root, run_name=run_name)
        training.set_display_name("Train (1 epoch, T4)").set_caching_options(False).after(pre)
        evaluation = eval_job(project=project, location=config.region,
                              run_uri=run_uri)
        evaluation.set_display_name("Evaluate (T4)").set_caching_options(False).after(training)

    return aeroid_pipeline


def compile_pipeline(config: Config, template_path: Path) -> None:
    template_path.parent.mkdir(parents=True, exist_ok=True)
    compiler.Compiler().compile(build_pipeline(config), package_path=str(template_path))


def reserve_run(config: Config, client: storage.Client) -> None:
    """Refuse an existing run, then atomically reserve this name for this submission.

    The marker deliberately remains after failures: retries use a new run name.
    The trainer writes into this prefix without overwriting any earlier model.
    """
    bucket_name, prefix = split_gcs_uri(config.run_uri)
    bucket = client.bucket(bucket_name)
    if next(iter(client.list_blobs(bucket_name, prefix=f"{prefix}/", max_results=1)), None):
        raise ValueError(f"Refusing to overwrite existing run {config.run_uri}; use a new run-name")
    bucket.blob(f"{prefix}/PIPELINE_RUN.json").upload_from_string(
        json.dumps({**asdict(config), "reserved_at": timestamp(), "epochs": 1}, indent=2),
        content_type="application/json", if_generation_match=0,
    )


def write_record(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    temporary.replace(path)


def submit_pipeline(config: Config, template_path: Path, record_path: Path) -> dict:
    config.validate()
    client = storage.Client(project=config.project)
    reserve_run(config, client)
    job = aiplatform.PipelineJob(
        display_name=config.run_name,
        job_id=config.run_name,
        template_path=str(template_path),
        pipeline_root=config.pipeline_root,
        parameter_values={"project": config.project, "data_root": config.data_root,
                          "processed_uri": f"{config.data_root}/processed",
                          "runs_root": f"{config.data_root}/runs",
                          "run_uri": config.run_uri, "run_name": config.run_name},
        enable_caching=False,
        project=config.project,
        location=config.region,
        labels={"component": "aeroid-pipeline", "milestone": "ms3"},
    )
    job.submit(service_account=config.service_account, enable_preflight_validations=True)
    resource_name = job.resource_name
    console_url = (
        f"https://console.cloud.google.com/vertex-ai/locations/{config.region}/pipelines/"
        f"runs/{resource_name.rsplit('/', 1)[-1]}?project={config.project}"
    )
    record = {
        **asdict(config), "epochs": 1, "run_uri": config.run_uri,
        "resource_name": resource_name, "console_url": console_url,
        "submitted_at": timestamp(),
        "template_sha256": hashlib.sha256(template_path.read_bytes()).hexdigest(),
    }
    record["state"] = job.state.name
    write_record(record_path, record)
    print(f"Pipeline: {console_url}\nModel outputs: {config.run_uri}", flush=True)
    try:
        job.wait()
    finally:
        record.update(state=job.state.name, last_checked_at=timestamp())
        write_record(record_path, record)
    return record


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--compile-only", action="store_true",
                        help="Compile locally without accessing Google Cloud")
    parser.add_argument("--project", default="ac215-aeroid")
    parser.add_argument("--region", default=REGION, choices=[REGION])
    parser.add_argument("--bucket", default="gs://ac215-aeroid-data",
                        help="Data root containing raw/, processed/, and runs/")
    parser.add_argument("--pipeline-root", default=None)
    parser.add_argument("--data-image", default=None)
    parser.add_argument("--model-image", default=None)
    parser.add_argument("--service-account", default=None)
    parser.add_argument("--run-name", default=None,
                        help="New run name; default: pipeline-demo-<UTC timestamp>-<random suffix>")
    parser.add_argument("--template-path", type=Path, default=ROOT / "vertex/pipeline.yaml")
    parser.add_argument("--record-path", type=Path,
                        default=ROOT / "docs/milestone3/pipeline_run.json")
    return parser.parse_args(argv)


def main(argv=None) -> None:
    args = parse_args(argv)
    bucket = args.bucket.rstrip("/")
    repository = f"{args.region}-docker.pkg.dev/{args.project}/aeroid"
    config = Config(
        project=args.project, region=args.region, data_root=bucket,
        pipeline_root=args.pipeline_root or f"{bucket}/pipeline-root/",
        data_image=args.data_image or f"{repository}/data-pipeline:v1",
        model_image=args.model_image or f"{repository}/model-gpu:v4",
        service_account=args.service_account or f"aeroid-vertex@{args.project}.iam.gserviceaccount.com",
        run_name=args.run_name or unique_run_name(),
    )
    compile_pipeline(config, args.template_path)
    print(f"Compiled pipeline to {args.template_path}", flush=True)
    if not args.compile_only:
        submit_pipeline(config, args.template_path, args.record_path)


if __name__ == "__main__":
    main()
