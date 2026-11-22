import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from aeroid_app import model as model_module
from aeroid_app.api import app
from aeroid_app.model import eval_transform, get_predictor

client = TestClient(app)

# Smallest valid PNG (1x1 pixel)
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)
CONTRACT = {"filename", "is_stub", "vit", "ocr", "registry", "final"}


@pytest.fixture(autouse=True)
def empty_data_dir(tmp_path, monkeypatch):
    """Point the app at an empty data folder, so every test starts with no trained model."""
    monkeypatch.setenv("AEROID_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AEROID_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("AEROID_MODEL_URI", raising=False)
    monkeypatch.delenv("AEROID_MANIFEST_URI", raising=False)
    get_predictor.cache_clear()
    yield tmp_path
    get_predictor.cache_clear()


@pytest.fixture
def fake_run(empty_data_dir):
    """A tiny trained-model folder shaped like train.py's output, with random weights.
    It records img_size 64, so the test also checks that the app reads args.json."""
    import timm
    import torch

    run = empty_data_dir / "runs" / "test_run"
    run.mkdir(parents=True)
    classes = ["737-800", "A320", "Cessna 172"]
    model = timm.create_model("vit_tiny_patch16_224", pretrained=False, num_classes=len(classes),
                              img_size=64)
    torch.save(model.state_dict(), run / "best.pt")
    (run / "classes.json").write_text(json.dumps(classes))
    (run / "args.json").write_text(json.dumps(
        {"model": "vit_tiny_patch16_224", "img_size": 64, "eval_mode": "crop", "run_name": "test_run"}))
    processed = empty_data_dir / "processed"
    processed.mkdir()
    (processed / "manifest.csv").write_text(
        "image_id,split,variant,family,manufacturer\n"
        "1,train,737-800,Boeing 737,Boeing\n"
        "2,train,A320,A320,Airbus\n"
        "3,train,Cessna 172,Cessna 172,Cessna\n"
    )
    return classes


def jpeg_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (400, 300), (120, 160, 200)).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_health_without_model():
    assert client.get("/health").json() == {"status": "ok", "model": "stub"}


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200 and "AeroID" in r.text


def test_stylesheet_served():
    r = client.get("/static/site.css")
    assert r.status_code == 200 and "text/css" in r.headers["content-type"]


def test_planned_pages_show_coming_soon():
    for path in ("/hangar", "/play", "/gallery", "/ask"):
        r = client.get(path)
        assert r.status_code == 200 and "COMING SOON" in r.text


def test_predict_without_model_returns_stub():
    r = client.post("/predict", files={"file": ("plane.png", PNG, "image/png")})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == CONTRACT
    assert body["is_stub"] is True
    assert set(body["vit"]) == {"variant", "family", "manufacturer", "confidence"}


def test_predict_rejects_non_image():
    r = client.post("/predict", files={"file": ("notes.txt", b"hi", "text/plain")})
    assert r.status_code == 415


def test_predict_with_model_runs_vit(fake_run):
    r = client.post("/predict", files={"file": ("plane.jpg", jpeg_bytes(), "image/jpeg")})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == CONTRACT
    assert body["is_stub"] is False
    assert body["vit"]["variant"] in fake_run
    assert body["vit"]["manufacturer"] in {"Boeing", "Airbus", "Cessna"}
    assert 0.0 <= body["vit"]["confidence"] <= 1.0
    assert body["ocr"]["registration"] is None
    assert client.get("/health").json() == {"status": "ok", "model": "test_run"}


def test_predict_with_model_rejects_corrupt_image(fake_run):
    r = client.post("/predict", files={"file": ("bad.jpg", b"not really a jpeg", "image/jpeg")})
    assert r.status_code == 400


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
    assert sorted(requested) == ["gs://bucket/runs/test_run/" + n
                                 for n in ("args.json", "best.pt", "classes.json")]


def test_prediction_is_logged(capsys):
    client.post("/predict", files={"file": ("plane.png", PNG, "image/png")})
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith("{")]
    log = next(l for l in lines if l["message"] == "prediction")
    assert log["severity"] == "INFO" and "latency_ms" in log and log["is_stub"] is True


def test_rejection_is_logged_as_warning(capsys):
    client.post("/predict", files={"file": ("notes.txt", b"hi", "text/plain")})
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith("{")]
    assert any(l["message"] == "predict_rejected" and l["severity"] == "WARNING" for l in lines)


def test_startup_loads_model(fake_run):
    with TestClient(app) as started:  # runs the startup (lifespan) step
        assert started.get("/health").json()["model"] == "test_run"
