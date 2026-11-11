import json
from pathlib import Path

import pytest

from aeroid_data_pipeline import gcs


class FakeBlob:
    def __init__(self, name, payload=b"image", generation=1, fail=False):
        self.name = name
        self.payload = payload
        self.size = len(payload)
        self.generation = generation
        self.fail = fail
        self.downloads = 0

    def download_to_filename(self, filename, if_generation_match):
        assert if_generation_match == self.generation
        self.downloads += 1
        Path(filename).write_bytes(self.payload)
        if self.fail:
            raise OSError("download interrupted")


class FakeBucket:
    def __init__(self, blobs=(), fail_upload=None):
        self.blobs = list(blobs)
        self.uploads = []
        self.fail_upload = fail_upload
        self.prefix = None

    def list_blobs(self, prefix):
        self.prefix = prefix
        return [b for b in self.blobs if b.name.startswith(prefix)]

    def blob(self, name):
        bucket = self

        class Upload:
            def upload_from_filename(self, path):
                if name == bucket.fail_upload:
                    raise OSError("upload interrupted")
                bucket.uploads.append((name, Path(path).read_bytes()))

        return Upload()


def use_bucket(monkeypatch, bucket):
    class Client:
        def bucket(self, name):
            assert name == "test-bucket"
            return bucket

    monkeypatch.setattr(gcs, "_client", Client)


@pytest.mark.parametrize("uri", ["gs://", "gs:///raw", "s3://test-bucket/raw",
                                  "gs://test-bucket/../raw", "gs://test-bucket/raw?x=1",
                                  "gs://user@test-bucket/raw"])
def test_reject_invalid_uri(uri):
    with pytest.raises(ValueError):
        gcs.split_uri(uri)


def test_download_caches_generations_and_preserves_layout(tmp_path, monkeypatch):
    image = FakeBlob("raw/fgvc/data/images/0001.jpg")
    record = FakeBlob("raw/INGEST.json", b'{"archive_verified": true}')
    bucket = FakeBucket([image, record, FakeBlob("raw-other/not-ours.jpg")])
    use_bucket(monkeypatch, bucket)
    dest = tmp_path / "raw"
    gcs.download_prefix("gs://test-bucket/raw", dest)
    assert bucket.prefix == "raw/"
    assert (dest / "fgvc/data/images/0001.jpg").read_bytes() == b"image"
    assert json.loads((dest / "INGEST.json").read_text())["archive_verified"]
    gcs.download_prefix("gs://test-bucket/raw", dest)
    assert image.downloads == record.downloads == 1
    image.payload, image.generation = b"newer", 2  # same size, changed contents
    gcs.download_prefix("gs://test-bucket/raw", dest)
    assert image.downloads == 2
    assert (dest / "fgvc/data/images/0001.jpg").read_bytes() == b"newer"
    bucket.blobs.remove(record)
    gcs.download_prefix("gs://test-bucket/raw", dest)
    assert not (dest / "INGEST.json").exists()


def test_failed_download_does_not_replace_good_cached_file(tmp_path, monkeypatch):
    blob = FakeBlob("raw/image.jpg")
    use_bucket(monkeypatch, FakeBucket([blob]))
    dest = tmp_path / "raw"
    gcs.download_prefix("gs://test-bucket/raw", dest)
    blob.payload, blob.generation, blob.fail = b"other", 2, True
    with pytest.raises(OSError, match="interrupted"):
        gcs.download_prefix("gs://test-bucket/raw", dest)
    assert (dest / "image.jpg").read_bytes() == b"image"
    assert not list(dest.glob("*.part"))
    blob.fail = False
    gcs.download_prefix("gs://test-bucket/raw", dest)
    assert (dest / "image.jpg").read_bytes() == b"other"


def test_retry_drops_stale_provenance_from_interrupted_first_copy(tmp_path, monkeypatch):
    record = FakeBlob("raw/INGEST.json", b'{"archive_verified": true}')
    image = FakeBlob("raw/image.jpg", fail=True)
    bucket = FakeBucket([record, image])
    use_bucket(monkeypatch, bucket)
    dest = tmp_path / "raw"
    with pytest.raises(OSError, match="interrupted"):
        gcs.download_prefix("gs://test-bucket/raw", dest)
    assert (dest / "INGEST.json").is_file()
    assert not (tmp_path / ".raw-gcs-cache.json").exists()
    bucket.blobs.remove(record)
    image.fail = False
    gcs.download_prefix("gs://test-bucket/raw", dest)
    assert not (dest / "INGEST.json").exists()


def test_download_rejects_path_traversal(tmp_path, monkeypatch):
    use_bucket(monkeypatch, FakeBucket([FakeBlob("raw/../outside.txt")]))
    with pytest.raises(ValueError, match="unsafe object path"):
        gcs.download_prefix("gs://test-bucket/raw", tmp_path / "raw")
    assert not (tmp_path / "outside.txt").exists()


def test_missing_prefix_is_distinct_from_local_file_failure(tmp_path, monkeypatch):
    use_bucket(monkeypatch, FakeBucket())
    with pytest.raises(gcs.EmptyPrefixError):
        gcs.download_prefix("gs://test-bucket/raw", tmp_path / "raw")


@pytest.mark.parametrize("fail", [False, True])
def test_upload_publishes_version_only_after_all_files_succeed(tmp_path, monkeypatch, fail):
    (tmp_path / "DATASET_VERSION.json").write_text('{"version_id": "abc"}')
    (tmp_path / "manifest.csv").write_text("image_id\n0001\n")
    (tmp_path / "image.jpg").write_bytes(b"image")
    bucket = FakeBucket(fail_upload="processed/image.jpg" if fail else None)
    use_bucket(monkeypatch, bucket)
    if fail:
        with pytest.raises(OSError, match="interrupted"):
            gcs.upload_dir(tmp_path, "gs://test-bucket/processed")
        assert "processed/DATASET_VERSION.json" not in [name for name, _ in bucket.uploads]
    else:
        gcs.upload_dir(tmp_path, "gs://test-bucket/processed")
        assert bucket.uploads[-1][0] == "processed/DATASET_VERSION.json"
        assert len(bucket.uploads) == 3
