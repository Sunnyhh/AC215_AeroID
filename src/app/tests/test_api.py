import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from aeroid_app import model as model_module
from aeroid_app.api import app
from aeroid_app.model import eval_transform, get_predictor
from aeroid_app.pipeline import get_pipeline

client = TestClient(app)

# Smallest valid PNG (1x1 pixel)
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
CONTRACT = {
    "schema_version",
    "request_id",
    "filename",
    "is_stub",
    "crop_applied",
    "user_registration",
    "pipeline",
    "vit",
    "ocr",
    "registry",
    "router",
    "final",
}


@pytest.fixture(autouse=True)
def empty_data_dir(tmp_path, monkeypatch):
    """Point the app at an empty data folder, so every test starts with no trained model."""
    monkeypatch.setenv("AEROID_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AEROID_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("AEROID_MODEL_URI", raising=False)
    monkeypatch.delenv("AEROID_MANIFEST_URI", raising=False)
    monkeypatch.delenv("AEROID_LOW_CONFIDENCE_THRESHOLD", raising=False)
    monkeypatch.delenv("AEROID_FAMILY_CONFIDENCE_THRESHOLD", raising=False)
    monkeypatch.delenv("AEROID_HIGH_CONFIDENCE_THRESHOLD", raising=False)
    get_predictor.cache_clear()
    get_pipeline.cache_clear()
    yield tmp_path
    get_predictor.cache_clear()
    get_pipeline.cache_clear()


@pytest.fixture
def fake_run(empty_data_dir):
    """A tiny trained-model folder shaped like train.py's output, with random weights.
    It records img_size 64, so the test also checks that the app reads args.json."""
    import timm
    import torch

    run = empty_data_dir / "runs" / "test_run"
    run.mkdir(parents=True)
    classes = ["737-800", "737-900", "A320", "Cessna 172"]
    model = timm.create_model(
        "vit_tiny_patch16_224",
        pretrained=False,
        num_classes=len(classes),
        img_size=64,
    )
    torch.save(model.state_dict(), run / "best.pt")
    (run / "classes.json").write_text(json.dumps(classes))
    (run / "args.json").write_text(
        json.dumps(
            {
                "model": "vit_tiny_patch16_224",
                "img_size": 64,
                "eval_mode": "crop",
                "run_name": "test_run",
            }
        )
    )
    processed = empty_data_dir / "processed"
    processed.mkdir()
    (processed / "manifest.csv").write_text(
        "image_id,split,variant,family,manufacturer\n"
        "1,train,737-800,Boeing 737,Boeing\n"
        "2,train,737-900,Boeing 737,Boeing\n"
        "3,train,A320,A320,Airbus\n"
        "4,train,Cessna 172,Cessna 172,Cessna\n"
    )
    return classes


def jpeg_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (400, 300), (120, 160, 200)).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_root_returns_service_metadata():
    r = client.get("/")
    assert r.status_code == 200
    body = r.json()
    assert body["service"] == "aeroid-api"
    assert body["docs"] == "/docs"
    assert body["health"] == "/health"
    assert body["catalog"] == "/catalog"


def test_health_without_model():
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["model"] == "stub"
    assert body["is_stub"] is True
    assert body["stages"] == {
        "vit": "stub",
        "ocr": "stub",
        "registry": "stub",
        "router": "stub",
        "synthesis": "stub",
    }


def test_pipeline_is_cached_singleton_across_requests(fake_run):
    first = get_pipeline()
    second = get_pipeline()
    assert first is second


def test_catalog_without_model_marks_100_fgvc_classes():
    r = client.get("/catalog")
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "stub"
    assert body["supported_count"] == 100
    assert body["upcoming_count"] > 0
    assert body["total_classes"] == body["supported_count"] + body["upcoming_count"]
    by_variant = {c["variant"]: c for c in body["classes"]}
    assert by_variant["737-800"]["in_model"] is True
    assert by_variant["787-9"]["in_model"] is False


def test_catalog_with_model_reflects_loaded_classes(fake_run):
    r = client.get("/catalog")
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "test_run"
    by_variant = {c["variant"]: c for c in body["classes"]}
    assert by_variant["737-800"]["in_model"] is True
    assert by_variant["737-900"]["in_model"] is True
    assert by_variant["A320"]["in_model"] is True
    assert by_variant["747-400"]["in_model"] is False


def test_predict_without_model_returns_stub():
    r = client.post("/predict", files={"file": ("plane.png", PNG, "image/png")})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == CONTRACT
    assert body["schema_version"] == 2
    assert body["is_stub"] is True
    assert body["vit"]["status"] == "stub"
    assert len(body["vit"]["top_k"]) == 5
    assert body["vit"]["family_confidence"] >= body["vit"]["confidence"]
    assert body["ocr"]["status"] == "stub"
    assert body["registry"]["status"] == "stub"
    assert body["router"]["status"] == "stub"
    assert body["final"]["status"] == "stub"
    assert body["final"]["answer_kind"] == "variant"


def test_predict_rejects_non_image():
    r = client.post("/predict", files={"file": ("notes.txt", b"hi", "text/plain")})
    assert r.status_code == 415


def test_predict_with_model_runs_vit_and_server_crop(fake_run):
    r = client.post(
        "/predict",
        params={"top_k": 3},
        data={"crop_x": "0.1", "crop_y": "0.15", "crop_w": "0.8", "crop_h": "0.7"},
        files={"file": ("plane.jpg", jpeg_bytes(), "image/jpeg")},
    )
    assert r.status_code == 200
    body = r.json()
    assert set(body) == CONTRACT
    assert body["is_stub"] is False
    assert body["crop_applied"] is True
    assert body["pipeline"]["model"] == "test_run"
    assert body["vit"]["status"] == "ok"
    assert body["vit"]["variant"] in fake_run
    assert body["vit"]["manufacturer"] in {"Boeing", "Airbus", "Cessna"}
    assert 0.0 <= body["vit"]["confidence"] <= 1.0
    assert body["vit"]["family_confidence"] >= body["vit"]["confidence"] - 1e-4
    assert len(body["vit"]["top_k"]) == 3
    assert body["vit"]["model_view_box"] is not None
    assert 0.0 <= body["vit"]["model_view_box"]["x"] < 1.0
    assert body["vit"]["attention_map"] is not None
    g = body["vit"]["attention_map"]["grid_size"]
    assert g >= 2
    assert len(body["vit"]["attention_map"]["values"]) == g * g
    assert body["ocr"]["status"] == "not_configured"
    assert body["registry"]["status"] == "not_configured"
    assert body["router"]["status"] == "not_configured"
    assert body["final"]["status"] == "ok"
    assert body["final"]["decided_by"] == "vit"

    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert health["model"] == "test_run"
    assert health["is_stub"] is False
    assert health["img_size"] == 64
    assert health["num_classes"] == 4
    assert health["stages"] == {
        "vit": "ok",
        "ocr": "not_configured",
        "registry": "not_configured",
        "router": "not_configured",
        "synthesis": "ok",
    }


def test_predict_rejects_partial_crop_coordinates(fake_run):
    r = client.post(
        "/predict",
        data={"crop_x": "0.1", "crop_y": "0.1"},
        files={"file": ("plane.jpg", jpeg_bytes(), "image/jpeg")},
    )
    assert r.status_code == 422


def test_predict_accepts_optional_user_registration(fake_run, monkeypatch):
    monkeypatch.setenv("AEROID_REGISTRY_PROVIDER", "demo")
    get_pipeline.cache_clear()
    r = client.post(
        "/predict",
        data={"registration": "f gkxv"},
        files={"file": ("a320.jpg", jpeg_bytes(), "image/jpeg")},
    )
    assert r.status_code == 200
    body = r.json()
    # User-entered registration stays distinct from OCR (never fakes OCR ok / 1.0)
    assert body["user_registration"] == "F-GKXV"
    assert body["ocr"]["status"] == "not_configured"
    assert body["ocr"]["confidence"] is None
    # Demo registry explicitly discloses stub status and demo_sample_records source
    assert body["registry"]["status"] == "stub"
    assert body["registry"]["is_demo"] is True
    assert body["registry"]["source"] == "demo_sample_records"
    assert body["registry"]["record_date"] is None
    assert body["registry"]["mapped_variant"] == "A320"
    assert body["registry"]["operator"] == "Air France"
    # Health also reports registry as stub (never live ok)
    health = client.get("/health").json()
    assert health["stages"]["registry"] == "stub"


def test_predict_low_confidence_threshold_abstains_honestly(fake_run, monkeypatch):
    monkeypatch.setenv("AEROID_HIGH_CONFIDENCE_THRESHOLD", "0.999")
    monkeypatch.setenv("AEROID_FAMILY_CONFIDENCE_THRESHOLD", "0.999")
    monkeypatch.setenv("AEROID_LOW_CONFIDENCE_THRESHOLD", "0.999")
    r = client.post("/predict", files={"file": ("plane.jpg", jpeg_bytes(), "image/jpeg")})
    assert r.status_code == 200
    body = r.json()
    assert body["vit"]["is_low_confidence"] is True
    assert body["final"]["answer_kind"] == "uncertain"
    assert body["final"]["is_uncertain"] is True
    assert body["final"]["method"] == "abstain"


def test_predict_with_model_rejects_corrupt_image(fake_run):
    r = client.post("/predict", files={"file": ("bad.jpg", b"not really a jpeg", "image/jpeg")})
    assert r.status_code == 400


def test_feedback_endpoint_records_jsonl_and_logs(empty_data_dir, capsys):
    r = client.post(
        "/feedback",
        json={
            "request_id": "req12345",
            "verdict": "wrong",
            "predicted_type": "Airbus A318",
            "correct_variant": "A320",
            "note": "Side view from gate",
        },
    )
    assert r.status_code == 200
    assert r.json() == {"status": "recorded", "request_id": "req12345", "verdict": "wrong"}
    stored = (empty_data_dir / "feedback" / "feedback.jsonl").read_text().splitlines()
    assert len(stored) == 1
    entry = json.loads(stored[0])
    assert entry["request_id"] == "req12345" and entry["correct_variant"] == "A320"
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert any(line["message"] == "prediction_feedback" and line["request_id"] == "req12345" for line in lines)


def test_eval_transform_matches_training():
    """384 px crop mode = resize to 439, center-crop 384 (as in the model's data.py)."""
    image = Image.new("RGB", (800, 500))
    assert tuple(eval_transform("crop", 384)(image).shape) == (3, 384, 384)
    assert tuple(eval_transform("squash", 384)(image).shape) == (3, 384, 384)
    assert eval_transform("crop", 384).transforms[0].size == 439


def test_model_downloaded_from_gcs(fake_run, empty_data_dir, monkeypatch):
    """With a gs:// AEROID_MODEL_URI the run files are downloaded to the cache first."""
    source = empty_data_dir / "runs" / "test_run"
    requested = []

    def fake_download(uri, dest):
        requested.append(uri)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((source / uri.rsplit("/", 1)[-1]).read_bytes())
        return dest

    monkeypatch.setattr(model_module, "download_gcs", fake_download)
    monkeypatch.setenv("AEROID_MODEL_URI", "gs://bucket/runs/test_run")
    r = client.post("/predict", files={"file": ("plane.jpg", jpeg_bytes(), "image/jpeg")})
    assert r.status_code == 200 and r.json()["is_stub"] is False
    assert sorted(requested) == [
        "gs://bucket/runs/test_run/" + n for n in ("args.json", "best.pt", "classes.json")
    ]


def test_prediction_is_logged(capsys):
    client.post("/predict", files={"file": ("plane.png", PNG, "image/png")})
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    log = next(line for line in lines if line["message"] == "prediction")
    assert log["severity"] == "INFO" and "request_id" in log and log["is_stub"] is True
    assert "answer_kind" in log and "decided_by" in log


def test_rejection_is_logged_as_warning(capsys):
    client.post("/predict", files={"file": ("notes.txt", b"hi", "text/plain")})
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert any(line["message"] == "predict_rejected" and line["severity"] == "WARNING" for line in lines)


def test_startup_loads_model(fake_run):
    with TestClient(app) as started:  # runs the startup (lifespan) step
        assert started.get("/health").json()["model"] == "test_run"


def test_predict_stream_sends_one_json_line_per_stage_then_the_full_answer():
    r = client.post("/predict/stream", files={"file": ("plane.png", PNG, "image/png")})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/x-ndjson")
    events = [json.loads(line) for line in r.text.splitlines() if line]
    assert events[-1]["stage"] == "final" and set(events[-1]["data"]) == CONTRACT
    assert all(event["stage"] in {"vit", "ocr", "registry", "final"} for event in events)


def test_predict_stream_rejects_a_bad_upload_before_streaming():
    r = client.post("/predict/stream", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 415
