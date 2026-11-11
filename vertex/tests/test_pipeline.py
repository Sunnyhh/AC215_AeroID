"""Compile the real KFP graph; mock cloud clients so tests never submit paid work."""

import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml
from google.api_core.exceptions import PreconditionFailed

import pipeline


@pytest.fixture
def config():
    return pipeline.Config(
        project="ac215-aeroid", region="us-central1",
        data_root="gs://ac215-aeroid-data",
        pipeline_root="gs://ac215-aeroid-data/pipeline-root/",
        data_image="us-central1-docker.pkg.dev/ac215-aeroid/aeroid/data-pipeline:v1",
        model_image="us-central1-docker.pkg.dev/ac215-aeroid/aeroid/model-gpu:v4",
        service_account="aeroid-vertex@ac215-aeroid.iam.gserviceaccount.com",
        run_name="pipeline-demo-test",
    )


@pytest.fixture(autouse=True)
def prohibit_cloud_calls(monkeypatch):
    for module, name in [(pipeline.storage, "Client"), (pipeline.aiplatform, "PipelineJob")]:
        monkeypatch.setattr(module, name, Mock(side_effect=AssertionError("unexpected cloud call")))


@pytest.fixture(scope="module")
def compiled(tmp_path_factory):
    path = tmp_path_factory.mktemp("compiled") / "pipeline.yaml"
    pipeline.main(["--compile-only", "--template-path", str(path)])
    return yaml.safe_load(path.read_text())


def worker(compiled, name):
    params = compiled["components"][f"comp-{name}"]["inputDefinitions"]["parameters"]
    return params["worker_pool_specs"]["defaultValue"][0], params


def test_compile_only_never_accesses_cloud_clients(tmp_path):
    output = tmp_path / "offline.yaml"
    pipeline.main(["--compile-only", "--template-path", str(output)])
    assert yaml.safe_load(output.read_text())["pipelineInfo"]["name"] == "aeroid-ms3"
    pipeline.storage.Client.assert_not_called()
    pipeline.aiplatform.PipelineJob.assert_not_called()


def test_compiled_graph_has_three_ordered_uncached_steps(compiled):
    tasks = compiled["root"]["dag"]["tasks"]
    assert set(tasks) == {"preprocess", "train", "evaluate"}
    assert not tasks["preprocess"].get("dependentTasks")
    assert tasks["train"]["dependentTasks"] == ["preprocess"]
    assert tasks["evaluate"]["dependentTasks"] == ["train"]
    for task in tasks.values():
        assert not task["cachingOptions"].get("enableCache", False)
        assert task["inputs"]["parameters"]["location"]["runtimeValue"]["constant"] == "us-central1"


def test_training_uses_one_t4_and_the_existing_one_epoch_recipe(compiled, config):
    pool, params = worker(compiled, "train")
    assert pool["machine_spec"] == {
        "machine_type": "n1-standard-8", "accelerator_type": "NVIDIA_TESLA_T4",
        "accelerator_count": 1,
    }
    assert pool["replica_count"] == 1
    assert pool["disk_spec"] == {"boot_disk_type": "pd-ssd", "boot_disk_size_gb": 100}
    assert params["timeout"]["defaultValue"] == "18000s"
    container = pool["container_spec"]
    assert container["image_uri"] == config.model_image
    assert container["command"] == ["aeroid-model"]
    args = container["args"]
    assert args[args.index("--epochs") + 1] == "1"
    assert args[args.index("--img-size") + 1] == "384"
    assert args[args.index("--model") + 1] == "vit_small_patch16_384.augreg_in21k_ft_in1k"
    assert {"--require-cuda", "--crop-to-box", "--wandb"} <= set(args)
    assert args[args.index("--data-dir") + 1] == "{{$.inputs.parameters['processed_uri']}}"
    assert args[args.index("--out-dir") + 1] == "{{$.inputs.parameters['runs_root']}}"


def test_step_machines_and_wandb_credentials(compiled, config):
    preprocess, _ = worker(compiled, "preprocess")
    evaluation, _ = worker(compiled, "evaluate")
    assert preprocess["machine_spec"] == {"machine_type": "n1-standard-4"}
    assert evaluation["machine_spec"] == {
        "machine_type": "n1-standard-8", "accelerator_type": "NVIDIA_TESLA_T4",
        "accelerator_count": 1,
    }
    assert preprocess["container_spec"]["image_uri"] == config.data_image
    assert preprocess["container_spec"]["command"] == ["aeroid-data-pipeline"]
    assert preprocess["container_spec"]["args"][-3:] == ["preprocess", "--workers", "4"]
    assert evaluation["container_spec"]["command"] == ["aeroid-model-eval"]
    assert evaluation["container_spec"]["args"][1] == "{{$.inputs.parameters['run_uri']}}"
    for name in ("preprocess", "train", "evaluate"):
        pool, params = worker(compiled, name)
        assert params["service_account"]["defaultValue"] == config.service_account
        # Compound KFP placeholders are not resolved inside the CustomJob wrapper.
        assert all('"Concat"' not in arg for arg in pool["container_spec"]["args"])
        if name != "preprocess":
            env = {item["name"]: item["value"] for item in pool["container_spec"]["env"]}
            assert env == {
                "WANDB_SECRET": "projects/ac215-aeroid/secrets/wandb-api-key",
                "WANDB_ENTITY": "sunny_li-harvard-university", "WANDB_PROJECT": "aeroid",
            }


@pytest.mark.parametrize("changes", [
    {"region": "us-east1"}, {"run_name": "../best-model"}, {"run_name": "Bad Run"},
    {"data_root": "/data"}, {"data_root": "gs://"}, {"pipeline_root": "gs://bucket/../data"},
])
def test_invalid_configuration_is_rejected(config, changes):
    with pytest.raises(ValueError):
        replace(config, **changes).validate()


def test_default_run_names_are_distinct(config):
    first, second = pipeline.unique_run_name(), pipeline.unique_run_name()
    assert first != second
    replace(config, run_name=first).validate()


def test_existing_run_is_never_overwritten(config):
    client = Mock()
    client.list_blobs.return_value = iter([object()])
    with pytest.raises(ValueError, match="Refusing to overwrite"):
        pipeline.reserve_run(config, client)
    client.bucket.return_value.blob.assert_not_called()


def test_fresh_run_is_reserved_with_an_atomic_create(config):
    client = Mock()
    client.list_blobs.return_value = iter([])
    pipeline.reserve_run(config, client)
    client.list_blobs.assert_called_once_with(
        "ac215-aeroid-data", prefix="runs/pipeline-demo-test/", max_results=1,
    )
    client.bucket.return_value.blob.assert_called_once_with("runs/pipeline-demo-test/PIPELINE_RUN.json")
    upload = client.bucket.return_value.blob.return_value.upload_from_string
    assert upload.call_args.kwargs["if_generation_match"] == 0
    record = json.loads(upload.call_args.args[0])
    assert record["run_name"] == config.run_name
    assert record["epochs"] == 1


def test_conflicting_reservation_prevents_submission(config, monkeypatch, tmp_path):
    client = Mock()
    client.list_blobs.return_value = iter([])
    client.bucket.return_value.blob.return_value.upload_from_string.side_effect = PreconditionFailed(
        "another submission reserved the name"
    )
    monkeypatch.setattr(pipeline.storage, "Client", Mock(return_value=client))
    with pytest.raises(PreconditionFailed):
        pipeline.submit_pipeline(config, tmp_path / "pipeline.yaml", tmp_path / "run.json")
    pipeline.aiplatform.PipelineJob.assert_not_called()


@pytest.mark.parametrize("fails", [False, True])
def test_submission_waits_and_records_actual_state(config, monkeypatch, tmp_path, fails):
    template = tmp_path / "pipeline.yaml"
    template.write_text("compiled template")
    record_path = tmp_path / "run.json"
    client = Mock()
    client.list_blobs.return_value = iter([])
    monkeypatch.setattr(pipeline.storage, "Client", Mock(return_value=client))
    job = Mock(resource_name=f"projects/ac215-aeroid/locations/us-central1/pipelineJobs/{config.run_name}")
    job.state = SimpleNamespace(name="PIPELINE_STATE_RUNNING")

    def finish():
        job.state = SimpleNamespace(name="PIPELINE_STATE_FAILED" if fails else "PIPELINE_STATE_SUCCEEDED")
        if fails:
            raise RuntimeError("training failed")

    job.wait.side_effect = finish
    factory = Mock(return_value=job)
    monkeypatch.setattr(pipeline.aiplatform, "PipelineJob", factory)
    if fails:
        with pytest.raises(RuntimeError, match="training failed"):
            pipeline.submit_pipeline(config, template, record_path)
    else:
        pipeline.submit_pipeline(config, template, record_path)
    job.submit.assert_called_once_with(service_account=config.service_account,
                                      enable_preflight_validations=True)
    job.wait.assert_called_once_with()
    kwargs = factory.call_args.kwargs
    assert kwargs["enable_caching"] is False
    assert kwargs["location"] == "us-central1"
    assert kwargs["parameter_values"] == {
        "project": "ac215-aeroid", "data_root": "gs://ac215-aeroid-data",
        "processed_uri": "gs://ac215-aeroid-data/processed",
        "runs_root": "gs://ac215-aeroid-data/runs", "run_name": config.run_name,
        "run_uri": config.run_uri,
    }
    record = json.loads(record_path.read_text())
    assert record["state"] == job.state.name
    assert record["resource_name"] == job.resource_name
    assert record["console_url"].endswith(f"/{config.run_name}?project=ac215-aeroid")
    assert record["run_uri"] == config.run_uri
