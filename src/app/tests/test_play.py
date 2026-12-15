import json

import pytest
from fastapi.testclient import TestClient

from aeroid_app.api import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("AEROID_DATA_DIR", str(tmp_path))
    return tmp_path


def test_no_local_photos_means_an_empty_list():
    assert client.get("/play/rounds").json() == []
    assert client.get("/play/photos/01.jpg").status_code == 404


def test_serves_the_local_sample_and_nothing_else(data):
    folder = data / "play"
    folder.mkdir()
    (folder / "rounds.json").write_text(json.dumps({"rounds": [{"photo": "01.jpg"}]}))
    (folder / "01.jpg").write_bytes(b"jpeg")
    (data / "secret.jpg").write_bytes(b"secret")
    assert client.get("/play/rounds").json() == [{"photo": "01.jpg"}]
    assert client.get("/play/photos/01.jpg").content == b"jpeg"
    for name in ("rounds.json", "..%2Fsecret.jpg", "%2e%2e%2fsecret.jpg"):
        assert client.get(f"/play/photos/{name}").status_code == 404
