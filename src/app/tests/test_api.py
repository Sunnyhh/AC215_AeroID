from fastapi.testclient import TestClient

from aeroid_app.api import app

client = TestClient(app)

# Smallest valid PNG (1x1 pixel)
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200 and "AeroID" in r.text


def test_predict_returns_contract():
    r = client.post("/predict", files={"file": ("plane.png", PNG, "image/png")})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"filename", "is_stub", "vit", "ocr", "registry", "final"}
    assert body["filename"] == "plane.png"
    assert set(body["vit"]) == {"variant", "family", "manufacturer", "confidence"}


def test_predict_rejects_non_image():
    r = client.post("/predict", files={"file": ("notes.txt", b"hi", "text/plain")})
    assert r.status_code == 415
