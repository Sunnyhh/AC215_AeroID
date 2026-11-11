import importlib
import json
from unittest.mock import Mock

import pytest
from PIL import Image

from aeroid_data_pipeline.common import DATASET_NAME

module = importlib.import_module("aeroid_data_pipeline.preprocess")


class SerialPool:
    def __init__(self, workers):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def imap_unordered(self, fn, tasks, chunksize):
        return map(fn, tasks)


def test_changed_parameters_rebuild_cached_images_and_version(tmp_path, monkeypatch):
    data = tmp_path / "raw" / DATASET_NAME / "data"
    (data / "images").mkdir(parents=True)
    Image.new("RGB", (100, 120), "red").save(data / "images/0001.jpg")
    (data / "variants.txt").write_text("737-800\n")
    (tmp_path / "raw/INGEST.json").write_text(json.dumps({
        "archive_md5": "test-md5", "archive_verified": True}))
    row = {"image_id": "0001", "split": "train", "variant": "737-800",
           "family": "737", "manufacturer": "Boeing", "xmin": 1, "ymin": 2,
           "xmax": 90, "ymax": 100}
    monkeypatch.setattr(module, "load_annotations", lambda path: [row])
    monkeypatch.setattr(module, "Pool", SerialPool)
    first = module.preprocess(tmp_path, shortest_side=50)
    second = module.preprocess(tmp_path, shortest_side=40)
    image_path = tmp_path / "processed" / DATASET_NAME / "data/images/0001.jpg"
    with Image.open(image_path) as image:
        assert image.size == (40, 40)
    assert first["version_id"] != second["version_id"]
    assert second["raw_archive_md5"] == "test-md5"
    assert second["raw_archive_verified"]
    third = module.preprocess(tmp_path, shortest_side=40)
    assert third["version_id"] == second["version_id"]

    monkeypatch.setattr(module, "_process_one", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        module.preprocess(tmp_path, shortest_side=30)
    assert not (tmp_path / "processed/DATASET_VERSION.json").exists()
