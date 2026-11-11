"""Load the trained ViT from a training run and predict the aircraft in one photo.

The model container (src/model, train.py) writes each run to <out-dir>/<run>/:
  args.json     -> timm model name, img_size, eval_mode (how images were prepared)
  classes.json  -> class index -> variant name
  best.pt       -> the trained weights
Family and manufacturer come from the data pipeline's manifest.csv.

Where the run is read from:
  AEROID_MODEL_URI     a run folder, local path or gs:// URI
                       (Cloud Run: gs://ac215-aeroid-data/runs/vit-s16-384-box-strong-e30)
  AEROID_MANIFEST_URI  manifest.csv, local path or gs:// URI
                       (Cloud Run: gs://ac215-aeroid-data/processed/manifest.csv)
Without AEROID_MODEL_URI the app uses the newest run in data/runs/ (local development).
gs:// files are downloaded once to AEROID_CACHE_DIR (default /tmp/aeroid) at startup.

If no run is found, get_predictor() returns None and the API falls back to the stub,
so the app and its tests still work on machines without the trained weights.
"""

import csv
import io
import json
import os
from functools import lru_cache
from pathlib import Path

# Must match src/model/src/aeroid_model/data.py (eval_transform).
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
RUN_FILES = ("args.json", "classes.json", "best.pt")


def data_dir() -> Path:
    """$AEROID_DATA_DIR (set to /data in Docker), else <repo>/data when run from a checkout."""
    env = os.environ.get("AEROID_DATA_DIR")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        if (parent / "src" / "app" / "pyproject.toml").is_file():
            return parent / "data"
    return Path.cwd() / "data"


def cache_dir() -> Path:
    return Path(os.environ.get("AEROID_CACHE_DIR", "/tmp/aeroid"))


def is_gcs(uri: str) -> bool:
    return uri.startswith("gs://")


def download_gcs(uri: str, dest: Path) -> Path:
    """Copy one gs://bucket/path object to dest. Uses the Cloud Run service account
    (or your `gcloud auth application-default login` on a laptop)."""
    from google.cloud import storage

    bucket, _, name = uri[len("gs://"):].partition("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    storage.Client().bucket(bucket).blob(name).download_to_filename(dest)
    return dest


def has_run_files(run: Path) -> bool:
    return (run / "best.pt").is_file() and (run / "classes.json").is_file()


def find_run_dir() -> Path | None:
    """The run folder named by $AEROID_MODEL_URI (downloaded first if gs://),
    else the newest data/runs/<run>/ that holds best.pt and classes.json."""
    uri = os.environ.get("AEROID_MODEL_URI")
    if uri:
        if is_gcs(uri):
            uri = uri.rstrip("/")
            local = cache_dir() / "runs" / uri.rsplit("/", 1)[-1]
            for name in RUN_FILES:
                if not (local / name).is_file():
                    download_gcs(f"{uri}/{name}", local / name)
            return local
        run = Path(uri)
        if not has_run_files(run):
            raise FileNotFoundError(f"AEROID_MODEL_URI={uri} has no best.pt / classes.json")
        return run
    runs = data_dir() / "runs"
    if not runs.is_dir():
        return None
    candidates = [r for r in runs.iterdir() if has_run_files(r)]
    return max(candidates, key=lambda r: r.stat().st_mtime) if candidates else None


def find_manifest() -> Path:
    uri = os.environ.get("AEROID_MANIFEST_URI")
    if uri and is_gcs(uri):
        local = cache_dir() / "manifest.csv"
        return local if local.is_file() else download_gcs(uri, local)
    return Path(uri) if uri else data_dir() / "processed" / "manifest.csv"


def load_label_map(manifest: Path) -> dict[str, tuple[str, str]]:
    """variant -> (family, manufacturer), read from the data pipeline's manifest.csv."""
    if not manifest.is_file():
        return {}
    with manifest.open(newline="") as f:
        return {row["variant"]: (row["family"], row["manufacturer"]) for row in csv.DictReader(f)}


def eval_transform(mode: str, size: int):
    """Same as eval_transform in src/model/src/aeroid_model/data.py.

    crop:   Resize(size * 256/224) then CenterCrop(size)   (384 px -> resize 439, crop 384)
    squash: Resize((size, size))
    No banner crop and no box crop: user uploads have neither a banner nor a box.
    """
    from torchvision import transforms

    to_tensor = [transforms.ToTensor(), transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD)]
    if mode == "crop":
        return transforms.Compose([transforms.Resize(round(size * 256 / 224)),
                                   transforms.CenterCrop(size), *to_tensor])
    if mode == "squash":
        return transforms.Compose([transforms.Resize((size, size)), *to_tensor])
    raise ValueError(f"unknown eval mode {mode!r}")


class VitPredictor:
    """Holds the trained model in memory and predicts one image at a time."""

    def __init__(self, run_dir: Path, manifest: Path):
        import timm
        import torch

        self.torch = torch
        args = json.loads((run_dir / "args.json").read_text()) if (run_dir / "args.json").is_file() else {}
        # Older runs (before --img-size) were 224 px with the crop transform, as in eval.py.
        model_name = args.get("model", "vit_small_patch16_224.augreg_in21k_ft_in1k")
        self.img_size = args.get("img_size", 224)
        self.eval_mode = args.get("eval_mode", "crop")
        self.classes: list[str] = json.loads((run_dir / "classes.json").read_text())
        self.labels = load_label_map(manifest)
        self.run_name = args.get("run_name", run_dir.name)

        # Same architecture as training, without downloading pretrained weights:
        # our own trained weights from best.pt replace them.
        model = timm.create_model(model_name, pretrained=False, num_classes=len(self.classes),
                                  img_size=self.img_size)
        state = torch.load(run_dir / "best.pt", map_location="cpu", weights_only=True)
        model.load_state_dict(state)
        self.model = model.eval()
        self.transform = eval_transform(self.eval_mode, self.img_size)

    def predict(self, image_bytes: bytes) -> dict:
        """Return the top variant, its family and manufacturer, and the confidence (0-1)."""
        from PIL import Image

        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        batch = self.transform(image).unsqueeze(0)  # shape (1, 3, img_size, img_size)
        with self.torch.no_grad():
            probs = self.torch.softmax(self.model(batch), dim=1)[0]
        confidence, index = probs.max(dim=0)
        variant = self.classes[int(index)]
        family, manufacturer = self.labels.get(variant, ("unknown", "unknown"))
        return {"variant": variant, "family": family, "manufacturer": manufacturer,
                "confidence": round(float(confidence), 4)}


@lru_cache(maxsize=1)
def get_predictor() -> VitPredictor | None:
    """Load the model once; None when no trained run is available (stub mode).

    If AEROID_MODEL_URI is set but cannot be loaded, this raises instead of quietly
    serving the stub: on Cloud Run the new revision then fails to start and the
    previous working revision keeps serving traffic.
    """
    run = find_run_dir()
    if run is None:
        return None
    return VitPredictor(run, find_manifest())
