from pathlib import Path
from unittest.mock import Mock

import pytest

from aeroid_data_pipeline import cli, gcs


def test_local_run_does_not_use_gcs(tmp_path, monkeypatch):
    ingest, preprocess, download = Mock(), Mock(), Mock()
    monkeypatch.setattr(cli, "ingest", ingest)
    monkeypatch.setattr(cli, "preprocess", preprocess)
    monkeypatch.setattr(gcs, "download_prefix", download)
    cli.main(["--data-dir", str(tmp_path), "run", "--workers", "2"])
    ingest.assert_called_once_with(tmp_path, archive=None, download=False, force=False)
    preprocess.assert_called_once_with(tmp_path, shortest_side=320, quality=90,
                                      workers=2, force=False)
    download.assert_not_called()


def test_gcs_env_keeps_uri_and_preprocesses_after_raw_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("AEROID_DATA_DIR", "gs://test-bucket/prefix/")
    calls = []

    def download(uri, dest, skip_existing):
        calls.append(("download", uri))
        assert skip_existing
        dest.mkdir(parents=True)
        (dest / "INGEST.json").write_text('{"archive_md5": "verified"}')

    def preprocess(data_dir, **kwargs):
        calls.append(("preprocess", data_dir))
        assert (data_dir / "raw/INGEST.json").is_file()
        assert kwargs == {"shortest_side": 320, "quality": 90, "workers": 4, "force": True}

    def upload(src, uri):
        calls.append(("upload", uri))
        assert src.parent == calls[2][1]
        assert src.name == "processed"

    def extract(data_dir, archive, force):
        calls.append(("ingest", archive))
        assert archive == data_dir / "raw" / "fgvc-aircraft-2013b.tar.gz"
        assert not force

    monkeypatch.setattr(gcs, "download_prefix", download)
    monkeypatch.setattr(cli, "ingest", extract)
    monkeypatch.setattr(cli, "preprocess", preprocess)
    monkeypatch.setattr(gcs, "upload_dir", upload)
    cli.main(["--cache-dir", str(tmp_path), "preprocess", "--workers", "4"])
    assert calls[0] == ("download", "gs://test-bucket/prefix/raw")
    assert calls[1][0] == "ingest"
    assert calls[3] == ("upload", "gs://test-bucket/prefix/processed")


def test_extracted_raw_copy_skips_ingest(tmp_path, monkeypatch):
    def download(uri, dest, skip_existing):
        dest.mkdir(parents=True)
        (dest / "INGEST.json").write_text('{"archive_md5": "verified"}')

    monkeypatch.setattr(gcs, "download_prefix", download)
    monkeypatch.setattr(cli, "count_images", lambda images_dir: 10_000)
    ingest, preprocess = Mock(), Mock()
    monkeypatch.setattr(cli, "ingest", ingest)
    monkeypatch.setattr(cli, "preprocess", preprocess)
    monkeypatch.setattr(gcs, "upload_dir", Mock())
    cli.main(["--data-dir", "gs://test-bucket", "--cache-dir", str(tmp_path), "preprocess"])
    ingest.assert_not_called()
    preprocess.assert_called_once()


def test_missing_ingest_record_prevents_processing_and_upload(tmp_path, monkeypatch):
    monkeypatch.setattr(gcs, "download_prefix", lambda *a, **k: None)
    upload, preprocess = Mock(), Mock()
    monkeypatch.setattr(gcs, "upload_dir", upload)
    monkeypatch.setattr(cli, "preprocess", preprocess)
    with pytest.raises(SystemExit, match="INGEST.json is missing"):
        cli.main(["--data-dir", "gs://test-bucket", "--cache-dir", str(tmp_path), "preprocess"])
    preprocess.assert_not_called()
    upload.assert_not_called()


def test_failed_preprocessing_never_uploads(tmp_path, monkeypatch):
    def download(uri, dest, **kwargs):
        dest.mkdir(parents=True)
        (dest / "INGEST.json").write_text("{}")

    monkeypatch.setattr(gcs, "download_prefix", download)
    monkeypatch.setattr(cli, "count_images", lambda images_dir: 10_000)
    monkeypatch.setattr(cli, "preprocess", Mock(side_effect=ValueError("bad annotations")))
    upload = Mock()
    monkeypatch.setattr(gcs, "upload_dir", upload)
    with pytest.raises(ValueError, match="bad annotations"):
        cli.main(["--data-dir", "gs://test-bucket", "--cache-dir", str(tmp_path), "preprocess"])
    upload.assert_not_called()


def test_empty_cloud_root_bootstraps_raw_before_preprocess(tmp_path, monkeypatch):
    monkeypatch.setattr(gcs, "download_prefix", Mock(side_effect=gcs.EmptyPrefixError()))
    calls = []

    def ingest(data_dir, **kwargs):
        assert kwargs == {"archive": Path("source.tar.gz"), "download": False, "force": False}
        (data_dir / "raw").mkdir(parents=True)
        (data_dir / "raw/INGEST.json").write_text("{}")
        calls.append("ingest")

    monkeypatch.setattr(cli, "ingest", ingest)
    monkeypatch.setattr(cli, "count_images", lambda images_dir: 10_000)
    monkeypatch.setattr(cli, "preprocess", lambda *a, **k: calls.append("preprocess"))
    monkeypatch.setattr(gcs, "upload_dir", lambda src, uri, **kw: calls.append(uri))
    cli.main(["--data-dir", "gs://test-bucket", "--cache-dir", str(tmp_path),
              "run", "--archive", "source.tar.gz"])
    assert calls == ["ingest", "gs://test-bucket/raw", "preprocess", "gs://test-bucket/processed"]


def test_bad_uri_fails_before_any_cloud_call(monkeypatch):
    download = Mock()
    monkeypatch.setattr(gcs, "download_prefix", download)
    with pytest.raises(SystemExit):
        cli.main(["--data-dir", "gs:/test-bucket", "preprocess"])
    download.assert_not_called()
