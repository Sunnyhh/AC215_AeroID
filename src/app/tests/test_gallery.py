import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from aeroid_app import contributors, gallery, storage
from aeroid_app.api import app

client = TestClient(app)
PASSCODE = "test-shared-passcode"


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("AEROID_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("AEROID_2026_URI", raising=False)
    for clear in (storage._store_for.cache_clear, contributors.clear_cache, gallery.clear_cache):
        clear()
    contributors.set_passcode(PASSCODE)
    contributors.add("jeff")
    yield tmp_path / "aeroid_2026"
    for clear in (storage._store_for.cache_clear, contributors.clear_cache, gallery.clear_cache):
        clear()


def photo_with_gps(colour=(90, 140, 200)) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    exif.get_ifd(0x8825)[1] = "N"  # GPS block
    out = io.BytesIO()
    Image.new("RGB", (2400, 1600), colour).save(out, "JPEG", exif=exif)
    return out.getvalue()


def upload(data: bytes, **fields) -> str:
    reply = client.post(
        "/contribute", files={"file": ("DSC_1.jpg", data, "image/jpeg")},
        data={"variant": "A319", "registration": "g eupt", **fields},
        headers={"X-Contribute-Passcode": PASSCODE, "X-Contribute-Name": "jeff"})
    assert reply.status_code == 200, reply.text
    return reply.json()["image_id"]


def test_starts_empty_and_photos_are_private_unless_chosen():
    assert client.get("/gallery").json() == []
    image_id = upload(photo_with_gps())
    assert client.get("/gallery").json() == []
    assert client.get(f"/gallery/photos/{image_id}").status_code == 404


def test_a_chosen_photo_is_listed_without_the_contributor_name():
    image_id = upload(photo_with_gps(), gallery="true")
    [item] = client.get("/gallery").json()
    assert item["image_id"] == image_id
    assert item["aircraft"] == "Airbus A319" and item["registration"] == "G-EUPT"
    assert set(item) == {"image_id", "aircraft", "registration", "added_at"}


def test_the_public_copy_is_small_and_has_no_metadata(store):
    original = photo_with_gps()
    image_id = upload(original, gallery="true")
    reply = client.get(f"/gallery/photos/{image_id}")
    assert b"SecretCamera" in original and b"SecretCamera" not in reply.content
    with Image.open(io.BytesIO(reply.content)) as shown:
        assert max(shown.size) == gallery.MAX_SIDE and not shown.getexif()
    assert (store / "uploads" / f"{image_id}.jpg").read_bytes() == original


def test_uploading_again_without_the_choice_withdraws_it(store):
    image_id = upload(photo_with_gps(), gallery="true")
    upload(photo_with_gps())
    assert client.get("/gallery").json() == []
    assert client.get(f"/gallery/photos/{image_id}").status_code == 404
    assert (store / "uploads" / f"{image_id}.jpg").is_file()


def test_newest_comes_first_and_unlisted_types_use_the_typed_name():
    record = {"variant": "other", "other_type": "Airship", "registration": None}
    for image_id, day in (("f00000001", "2026-12-01"), ("f00000002", "2026-12-03"), ("f00000003", "2026-12-02")):
        gallery.publish(storage.get_store(), {**record, "image_id": image_id, "uploaded_at": day}, photo_with_gps())
    items = client.get("/gallery").json()
    assert [i["added_at"] for i in items] == ["2026-12-03", "2026-12-02", "2026-12-01"]
    assert {i["aircraft"] for i in items} == {"Airship"}


@pytest.mark.parametrize("name", ["contributors", "..%2Fuploads%2Ff0000000", "f0000000"])
def test_only_gallery_photos_can_be_fetched(name):
    assert client.get(f"/gallery/photos/{name}").status_code == 404


def test_withdrawing_from_the_bucket_tolerates_a_missing_photo():
    deleted = []

    class Blob:
        def __init__(self, name):
            self.name = name

        def exists(self):
            return self.name.endswith(".json")

        def delete(self):
            deleted.append(self.name)

    backend = storage.GcsBackend.__new__(storage.GcsBackend)
    backend.prefix, backend.bucket = "aeroid_2026", type("Bucket", (), {"blob": staticmethod(Blob)})
    gallery.withdraw(storage.UploadStore(backend), "f0000000")
    assert deleted == ["aeroid_2026/gallery/f0000000.json"]
