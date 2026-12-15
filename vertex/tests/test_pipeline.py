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


def test_compiled_graph_has_four_ordered_uncached_steps(compiled):
    tasks = compiled["root"]["dag"]["tasks"]
    assert set(tasks) == {"preprocess", "train", "evaluate", "gate-model"}
    assert not tasks["preprocess"].get("dependentTasks")
    assert tasks["train"]["dependentTasks"] == ["preprocess"]
    assert tasks["evaluate"]["dependentTasks"] == ["train"]
    assert tasks["gate-model"]["dependentTasks"] == ["evaluate"]
    for name, task in tasks.items():
        assert not task["cachingOptions"].get("enableCache", False)
        if name != "gate-model":
            location = task["inputs"]["parameters"]["location"]
            assert location["runtimeValue"]["constant"] == "us-central1"


def test_gate_step_gets_the_run_and_the_default_threshold(compiled):
    params = compiled["root"]["dag"]["tasks"]["gate-model"]["inputs"]["parameters"]
    assert params["min_val_acc"]["runtimeValue"]["constant"] == pipeline.MIN_VAL_ACC
    assert params["run_uri"]["componentInputParameter"] == "run_uri"
    assert params["project"]["componentInputParameter"] == "project"


def test_epochs_and_threshold_can_be_overridden(tmp_path):
    path = tmp_path / "pipeline.yaml"
    pipeline.main(["--compile-only", "--template-path", str(path),
                   "--epochs", "30", "--min-val-acc", "0.6"])
    compiled = yaml.safe_load(path.read_text())
    args = worker(compiled, "train")[0]["container_spec"]["args"]
    assert args[args.index("--epochs") + 1] == "30"
    gate = compiled["root"]["dag"]["tasks"]["gate-model"]["inputs"]["parameters"]
    assert gate["min_val_acc"]["runtimeValue"]["constant"] == 0.6


def gate_client(val_acc):
    """A fake bucket holding an eval.json with the given validation score."""
    client = Mock()
    blobs = {}

    def blob(name):
        if name not in blobs:
            blobs[name] = Mock()
            if name.endswith("eval.json"):
                blobs[name].download_as_text.return_value = json.dumps({
                    "dataset_version": "abc123def456",
                    "splits": {"val": {"mean_per_class_acc": val_acc}},
                })
        return blobs[name]

    client.bucket.return_value.blob.side_effect = blob
    return client, blobs


@pytest.mark.parametrize("val_acc, expected", [
    (0.709, "deploy"), (0.70, "deploy"), (0.6999, "reject"), (0.16, "reject"),
])
def test_gate_only_lets_models_at_or_above_the_threshold_deploy(monkeypatch, val_acc, expected):
    client, blobs = gate_client(val_acc)
    monkeypatch.setattr(pipeline.storage, "Client", Mock(return_value=client))
    run_uri = "gs://ac215-aeroid-data/runs/retrain-test"
    assert pipeline.gate_model("ac215-aeroid", run_uri, 0.70) == expected
    client.bucket.assert_called_once_with("ac215-aeroid-data")
    written = json.loads(blobs["runs/retrain-test/gate.json"].upload_from_string.call_args.args[0])
    assert written["decision"] == expected
    assert written["metric"] == "val_mean_per_class_acc"
    assert written["value"] == val_acc
    assert written["threshold"] == 0.70
    assert written["run_uri"] == run_uri
    assert written["dataset_version"] == "abc123def456"


def test_gate_fails_loudly_when_the_evaluation_has_no_validation_score(monkeypatch):
    client, blobs = gate_client(0.9)
    blobs["runs/r/eval.json"] = Mock()
    blobs["runs/r/eval.json"].download_as_text.return_value = json.dumps({"splits": {}})
    monkeypatch.setattr(pipeline.storage, "Client", Mock(return_value=client))
    with pytest.raises(KeyError):
        pipeline.gate_model("ac215-aeroid", "gs://ac215-aeroid-data/runs/r", 0.70)
    assert "runs/r/gate.json" not in blobs


def data_client(raw_generation, marker_generation):
    """A fake bucket whose raw/INGEST.json and retrain marker have these generations."""
    client = Mock()

    def get_blob(name):
        if name == "raw/INGEST.json":
            return Mock(generation=raw_generation) if raw_generation else None
        if name == pipeline.DATA_MARKER and marker_generation:
            marker = Mock()
            marker.download_as_text.return_value = json.dumps({"raw_generation": marker_generation})
            return marker
        return None

    client.bucket.return_value.get_blob.side_effect = get_blob
    return client


@pytest.mark.parametrize("raw, marker, expected", [
    (111, None, True),    # never retrained
    (222, 111, True),     # data re-ingested since the last retraining
    (111, 111, False),    # unchanged
])
def test_new_data_is_detected_from_the_raw_ingest_record(config, raw, marker, expected):
    assert pipeline.has_new_data(config, data_client(raw, marker)) is expected


def test_only_if_new_data_skips_submission_when_data_is_unchanged(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline.storage, "Client", Mock(return_value=data_client(111, 111)))
    record_path = tmp_path / "run.json"
    pipeline.main(["--only-if-new-data", "--template-path", str(tmp_path / "p.yaml"),
                   "--record-path", str(record_path)])
    pipeline.aiplatform.PipelineJob.assert_not_called()
    record = json.loads(record_path.read_text())
    assert record["state"] == "SKIPPED_NO_NEW_DATA"
    assert record["gate"] == {"decision": "skipped"}


def test_submission_remembers_which_raw_data_it_trained_on(config):
    client = data_client(333, 111)
    pipeline.mark_data_trained(config, client)
    client.bucket.return_value.blob.assert_called_once_with(pipeline.DATA_MARKER)
    marker = json.loads(client.bucket.return_value.blob.return_value.upload_from_string.call_args.args[0])
    assert marker["raw_generation"] == 333
    assert marker["run_name"] == config.run_name


@pytest.mark.parametrize("changes", [{"epochs": 0}, {"min_val_acc": 0}, {"min_val_acc": 70}])
def test_invalid_training_settings_are_rejected(config, changes):
    with pytest.raises(ValueError):
        replace(config, **changes).validate()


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
    client.bucket.return_value.get_blob.return_value = None
    gate = {"decision": "reject", "metric": "val_mean_per_class_acc", "value": 0.31,
            "threshold": 0.70}
    client.bucket.return_value.blob.return_value.download_as_text.return_value = json.dumps(gate)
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
    assert record["epochs"] == 1
    assert record["min_val_acc"] == pipeline.MIN_VAL_ACC
    # The gate decision is only recorded when the pipeline finished.
    assert record.get("gate") == (None if fails else gate)
