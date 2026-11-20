import csv
import json
from unittest.mock import Mock

import pytest
from PIL import Image

from aeroid_data_pipeline import cli, gcs
from aeroid_data_pipeline.aeroid_2026 import convert_2026, load_classes
from aeroid_data_pipeline.common import DATASET_NAME


def add_upload(root, image_id, variant="A319", registration="G-EUPT", fmt="JPEG",
               size=(600, 400), **extra):
    """Write one photo and its label record the way the contribute portal does."""
    uploads = root / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    extension = {"JPEG": "jpg", "PNG": "png"}[fmt]
    Image.new("RGB", size, "navy").save(uploads / f"{image_id}.{extension}", format=fmt)
    record = {"image_id": image_id, "image": f"{image_id}.{extension}", "variant": variant,
              "other_type": None, "registration": registration, "reg_legible": "yes",
              "photographer": "sunny", "original_filename": "DSC_0412.jpg", "sha256": "ab" * 32,
              **extra}
    (uploads / f"{image_id}.json").write_text(json.dumps(record))


def lines(path):
    return path.read_text().splitlines()


def test_bundled_classes_match_fgvc_shape():
    classes = load_classes()
    assert len(classes["variant"]) == 100 and len(classes["family"]) == 70
    assert len(classes["manufacturer"]) == 30
    assert classes["variant"] == sorted(classes["variant"])  # the order of FGVC's variants.txt
    assert classes["parents"]["737-800"] == ("Boeing 737", "Boeing")
    families = {family for family, _ in classes["parents"].values()}
    assert families == set(classes["family"])


def test_convert_writes_fgvc_layout(tmp_path):
    root = tmp_path / "aeroid_2026"
    add_upload(root, "f0000000a", variant="A319", registration="G-EUPT")
    add_upload(root, "f0000000b", variant="737-800", registration=None, reg_legible="no", fmt="PNG")
    add_upload(root, "f0000000c", variant="other", other_type="A320neo", registration="D-AINA")
    version = convert_2026(root)

    data = root / "v1" / DATASET_NAME / "data"
    # Same line format as FGVC: "<image_id> <label>", no header.
    assert lines(data / "images_test.txt") == ["f0000000a", "f0000000b"]
    assert lines(data / "images_variant_test.txt") == ["f0000000a A319", "f0000000b 737-800"]
    assert lines(data / "images_family_test.txt") == ["f0000000a A320", "f0000000b Boeing 737"]
    assert lines(data / "images_manufacturer_test.txt") == ["f0000000a Airbus", "f0000000b Boeing"]
    assert lines(data / "images_box.txt") == ["f0000000a 1 1 600 400", "f0000000b 1 1 600 400",
                                              "f0000000c 1 1 600 400"]
    assert lines(data / "variants.txt") == load_classes()["variant"]
    assert len(lines(data / "families.txt")) == 70 and len(lines(data / "manufacturers.txt")) == 30
    # "other" stays out of the class files but keeps its registration.
    assert lines(data / "images_registration_test.txt") == ["f0000000a G-EUPT", "f0000000c D-AINA"]
    for split in ("train", "val", "trainval"):
        assert (data / f"images_variant_{split}.txt").read_text() == ""

    # Every photo is a JPEG named by its id; the PNG was converted.
    assert sorted(p.name for p in (data / "images").iterdir()) == [
        "f0000000a.jpg", "f0000000b.jpg", "f0000000c.jpg"]
    with Image.open(data / "images" / "f0000000b.jpg") as image:
        assert image.format == "JPEG"
    assert (data / "images" / "f0000000a.jpg").read_bytes() == (
        root / "uploads" / "f0000000a.jpg").read_bytes()

    with (root / "v1" / "manifest.csv").open(newline="") as handle:
        rows = {row["image_id"]: row for row in csv.DictReader(handle)}
    assert rows["f0000000a"]["split"] == "test" and rows["f0000000a"]["registration"] == "G-EUPT"
    assert rows["f0000000c"]["split"] == "other" and rows["f0000000c"]["other_type"] == "A320neo"
    assert (rows["f0000000a"]["xmax"], rows["f0000000a"]["width"]) == ("600", "600")

    assert version["image_count"] == 3 and version["split_counts"] == {"test": 2, "other": 1}
    assert version["with_registration"] == 2 and version["variants_present"] == 2
    assert json.loads((root / "v1" / "DATASET_VERSION.json").read_text()) == version


def test_version_id_follows_the_labels(tmp_path):
    root = tmp_path / "aeroid_2026"
    add_upload(root, "f0000000a", variant="A319")
    first = convert_2026(root)
    assert convert_2026(root)["version_id"] == first["version_id"]
    add_upload(root, "f0000000a", variant="A320")  # the label was corrected
    assert convert_2026(root)["version_id"] != first["version_id"]


def test_deleted_upload_leaves_the_dataset(tmp_path):
    root = tmp_path / "aeroid_2026"
    add_upload(root, "f0000000a")
    add_upload(root, "f0000000b", registration="G-EUPU")
    convert_2026(root)
    for path in (root / "uploads").glob("f0000000b.*"):
        path.unlink()
    convert_2026(root)
    images = root / "v1" / DATASET_NAME / "data" / "images"
    assert [p.name for p in images.iterdir()] == ["f0000000a.jpg"]


def test_bad_records_fail_with_every_problem_listed(tmp_path):
    root = tmp_path / "aeroid_2026"
    add_upload(root, "f0000000a", variant="A330-343")
    add_upload(root, "f0000000b", variant="other")
    add_upload(root, "f0000000c", registration="g eupt")
    add_upload(root, "f0000000d", variant="A319", registration="G-EUPT")
    add_upload(root, "f0000000e", variant="A320", registration="G-EUPT")
    add_upload(root, "f0000000f")
    (root / "uploads" / "f0000000f.jpg").unlink()
    with pytest.raises(SystemExit) as error:
        convert_2026(root)
    message = str(error.value)
    for expected in ("unknown variant 'A330-343'", "'other' needs other_type",
                     "malformed registration 'g eupt'", "G-EUPT is labelled as different aircraft",
                     "f0000000f: image file"):
        assert expected in message
    assert not (root / "v1" / "DATASET_VERSION.json").exists()


def test_empty_or_missing_uploads_fail(tmp_path):
    with pytest.raises(SystemExit, match="no uploads found"):
        convert_2026(tmp_path / "aeroid_2026")
    (tmp_path / "aeroid_2026" / "uploads").mkdir(parents=True)
    with pytest.raises(SystemExit, match="no label records"):
        convert_2026(tmp_path / "aeroid_2026")


def test_cli_local(tmp_path, monkeypatch):
    convert = Mock()
    monkeypatch.setattr(cli, "convert_2026", convert)
    cli.main(["--data-dir", str(tmp_path), "convert-2026", "--version", "v2"])
    convert.assert_called_once_with(tmp_path / "aeroid_2026", version="v2")


def test_cli_cloud_downloads_converts_and_publishes(tmp_path, monkeypatch):
    calls = []

    def download(uri, dest):
        calls.append(("download", uri))
        add_upload(dest.parent, "f0000000a")

    def upload(src, uri):
        calls.append(("upload", uri))
        assert (src / "DATASET_VERSION.json").is_file()

    monkeypatch.setattr(gcs, "download_prefix", download)
    monkeypatch.setattr(gcs, "upload_dir", upload)
    cli.main(["--data-dir", "gs://test-bucket/prefix", "--cache-dir", str(tmp_path), "convert-2026"])
    assert calls == [("download", "gs://test-bucket/prefix/aeroid_2026/uploads"),
                     ("upload", "gs://test-bucket/prefix/aeroid_2026/v1")]
