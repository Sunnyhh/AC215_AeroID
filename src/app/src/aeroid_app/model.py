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
import threading
from functools import lru_cache
from pathlib import Path
from typing import Literal

from aeroid_app import taxonomy

# Must match src/model/src/aeroid_model/data.py (eval_transform).
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
RUN_FILES = ("args.json", "classes.json", "best.pt")
DEFAULT_LOW_CONFIDENCE_THRESHOLD = 0.35
DEFAULT_FAMILY_CONFIDENCE_THRESHOLD = 0.50
DEFAULT_HIGH_CONFIDENCE_THRESHOLD = 0.65


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(0.0, min(1.0, value))


def low_confidence_threshold() -> float:
    """Variant confidence below this threshold triggers uncertainty when family is also weak."""
    return _env_float("AEROID_LOW_CONFIDENCE_THRESHOLD", DEFAULT_LOW_CONFIDENCE_THRESHOLD)


def family_confidence_threshold() -> float:
    """Rolled-up family probability at or above this threshold supports a family-level answer."""
    return _env_float("AEROID_FAMILY_CONFIDENCE_THRESHOLD", DEFAULT_FAMILY_CONFIDENCE_THRESHOLD)


def high_confidence_threshold() -> float:
    """Top-1 variant confidence at or above this threshold supports a specific variant answer."""
    return _env_float("AEROID_HIGH_CONFIDENCE_THRESHOLD", DEFAULT_HIGH_CONFIDENCE_THRESHOLD)


def confidence_tier(confidence: float, threshold: float | None = None) -> Literal["high", "moderate", "low"]:
    low_cut = low_confidence_threshold() if threshold is None else threshold
    high_cut = max(high_confidence_threshold(), low_cut)
    if confidence < low_cut:
        return "low"
    if confidence >= high_cut:
        return "high"
    return "moderate"


def format_label(variant: str, manufacturer: str) -> str:
    if manufacturer == "unknown":
        return variant
    return taxonomy.display_name(variant, manufacturer)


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
    """variant -> (family, manufacturer), from manifest.csv with bundled taxonomy fallback."""
    labels = {
        row["variant"]: (row["family"], row["manufacturer"])
        for row in taxonomy.load_classes()
    }
    if manifest.is_file():
        with manifest.open(newline="") as f:
            for row in csv.DictReader(f):
                labels[row["variant"]] = (row["family"], row["manufacturer"])
    return labels


def compute_model_view_box(
    orig_w: int,
    orig_h: int,
    img_size: int,
    eval_mode: str,
    crop_box: tuple[float, float, float, float] | None = None,
) -> dict[str, float]:
    """Return the normalized [0, 1] source-image region actually fed into the ViT.

    Tracks both an optional user-supplied `crop_box` and the model's `eval_transform`
    (for `eval_mode="crop"`, Resize(size*256/224) + CenterCrop(size) trims the long
    edges of wide side-profile aircraft photographs).
    """
    if orig_w <= 0 or orig_h <= 0:
        return {"x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0}

    ox, oy, ow, oh = 0.0, 0.0, 1.0, 1.0
    sub_w, sub_h = orig_w, orig_h
    if crop_box is not None:
        cx, cy, cw, ch = crop_box
        x0 = max(0, min(orig_w - 1, round(cx * orig_w)))
        y0 = max(0, min(orig_h - 1, round(cy * orig_h)))
        x1 = max(x0 + 1, min(orig_w, round((cx + cw) * orig_w)))
        y1 = max(y0 + 1, min(orig_h, round((cy + ch) * orig_h)))
        if x1 - x0 >= 16 and y1 - y0 >= 16:
            ox, oy = x0 / orig_w, y0 / orig_h
            ow, oh = (x1 - x0) / orig_w, (y1 - y0) / orig_h
            sub_w, sub_h = x1 - x0, y1 - y0

    if eval_mode == "crop":
        short = round(img_size * 256 / 224)
        if sub_w < sub_h:
            rw = short
            rh = max(1, round(sub_h * short / sub_w))
        else:
            rh = short
            rw = max(1, round(sub_w * short / sub_h))
        rel_x = max(0.0, (rw - img_size) / 2.0) / rw
        rel_y = max(0.0, (rh - img_size) / 2.0) / rh
        rel_w = min(1.0, img_size / rw)
        rel_h = min(1.0, img_size / rh)
    else:
        rel_x, rel_y, rel_w, rel_h = 0.0, 0.0, 1.0, 1.0

    vx = max(0.0, min(1.0, ox + rel_x * ow))
    vy = max(0.0, min(1.0, oy + rel_y * oh))
    vw = max(0.001, min(1.0 - vx, rel_w * ow))
    vh = max(0.001, min(1.0 - vy, rel_h * oh))
    return {
        "x": round(vx, 4),
        "y": round(vy, 4),
        "width": round(vw, 4),
        "height": round(vh, 4),
    }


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
        self._lock = threading.Lock()
        self._capture_attn = False
        self._captured_attns: list = []
        self._supports_attention = False
        self._install_attention_hooks()

    def _install_attention_hooks(self) -> None:
        blocks = getattr(self.model, "blocks", None)
        if not blocks:
            return
        hooks_attached = 0
        for block in blocks:
            attn = getattr(block, "attn", None)
            attn_drop = getattr(attn, "attn_drop", None) if attn is not None else None
            if attn is None or attn_drop is None or not hasattr(attn, "fused_attn"):
                continue
            attn.fused_attn = False

            def _hook(_module, _inp, output):
                if self._capture_attn and output.ndim == 4:
                    self._captured_attns.append(output.detach()[0])

            attn_drop.register_forward_hook(_hook)
            hooks_attached += 1
        self._supports_attention = hooks_attached > 0

    def _compute_attention_rollout(self) -> dict | None:
        """Compute exact CLS-token 12-layer attention rollout (Abnar & Zuidema 2020).

        Uses vector-matrix products starting from the final block's CLS row (mathematically
        identical to multiplying full NxN matrices, ~500x fewer operations).
        """
        if not self._captured_attns:
            return None
        num_tokens = self._captured_attns[0].shape[-1]
        prefix_tokens = int(getattr(self.model, "num_prefix_tokens", 1))
        patch_count = num_tokens - prefix_tokens
        grid_size = round(patch_count**0.5)
        if grid_size * grid_size != patch_count or grid_size < 2:
            return None

        eye = self.torch.eye(num_tokens, device=self._captured_attns[0].device)
        vec = self.torch.zeros(num_tokens, device=self._captured_attns[0].device)
        vec[0] = 1.0
        for attn in reversed(self._captured_attns):
            mean_attn = attn.mean(dim=0)
            residual = 0.5 * mean_attn + 0.5 * eye
            residual = residual / residual.sum(dim=-1, keepdim=True).clamp(min=1e-6)
            vec = vec @ residual

        patch_scores = vec[prefix_tokens:].float()
        lo = float(self.torch.quantile(patch_scores, 0.35).item())
        hi = float(self.torch.quantile(patch_scores, 0.99).item())
        denom = max(1e-6, hi - lo)
        scaled = ((patch_scores - lo) / denom).clamp(0.0, 1.0)
        return {
            "grid_size": int(grid_size),
            "values": [round(float(v) * 100) for v in scaled.tolist()],
        }

    def predict(
        self,
        image_bytes: bytes,
        top_k: int = 5,
        crop_box: tuple[float, float, float, float] | None = None,
    ) -> dict:
        """Return top-K variants, rolled-up family confidence, crop box, and attention rollout.

        When `crop_box` (normalized x, y, width, height in [0, 1]) is supplied, the server
        crops the PIL image before applying the ViT eval transform while leaving the original
        bytes untouched for OCR.
        """
        from PIL import Image

        image = Image.open(io.BytesIO(image_bytes))
        if crop_box is None:
            # A camera original is far larger than the model's input. For a JPEG, `draft`
            # decodes it at a reduced size straight away (still at least twice the input
            # size), which is several times faster than decoding every pixel first.
            image.draft("RGB", (self.img_size * 2, self.img_size * 2))
        image = image.convert("RGB")
        orig_w, orig_h = image.size
        applied_crop: tuple[float, float, float, float] | None = None
        if crop_box is not None:
            cx, cy, cw, ch = crop_box
            x0 = max(0, min(orig_w - 1, round(cx * orig_w)))
            y0 = max(0, min(orig_h - 1, round(cy * orig_h)))
            x1 = max(x0 + 1, min(orig_w, round((cx + cw) * orig_w)))
            y1 = max(y0 + 1, min(orig_h, round((cy + ch) * orig_h)))
            if x1 - x0 >= 16 and y1 - y0 >= 16:
                image = image.crop((x0, y0, x1, y1))
                applied_crop = crop_box

        model_view_box = compute_model_view_box(
            orig_w, orig_h, self.img_size, self.eval_mode, applied_crop
        )
        batch = self.transform(image).unsqueeze(0)  # shape (1, 3, img_size, img_size)
        with self._lock, self.torch.no_grad():
            self._captured_attns.clear()
            self._capture_attn = self._supports_attention
            try:
                probs = self.torch.softmax(self.model(batch), dim=1)[0]
                attention_map = self._compute_attention_rollout() if self._supports_attention else None
            finally:
                self._capture_attn = False
                self._captured_attns.clear()

        k = max(1, min(top_k, len(self.classes)))
        values, indices = self.torch.topk(probs, k=k)

        candidates = []
        for conf, idx in zip(values.tolist(), indices.tolist(), strict=True):
            variant = self.classes[int(idx)]
            family, manufacturer = self.labels.get(variant, ("unknown", "unknown"))
            candidates.append(
                {
                    "variant": variant,
                    "family": family,
                    "manufacturer": manufacturer,
                    "label": format_label(variant, manufacturer),
                    "confidence": round(float(conf), 4),
                }
            )

        top1 = candidates[0]
        if top1["family"] != "unknown":
            family_indices = [
                i
                for i, cls_name in enumerate(self.classes)
                if self.labels.get(cls_name, ("unknown", "unknown"))[0] == top1["family"]
            ]
            family_conf = min(1.0, float(probs[family_indices].sum().item()))
        else:
            family_conf = float(top1["confidence"])

        threshold = low_confidence_threshold()
        tier = confidence_tier(top1["confidence"], threshold)
        return {
            "variant": top1["variant"],
            "family": top1["family"],
            "manufacturer": top1["manufacturer"],
            "label": top1["label"],
            "confidence": top1["confidence"],
            "family_confidence": round(family_conf, 4),
            "confidence_tier": tier,
            "is_low_confidence": top1["confidence"] < threshold,
            "top_k": candidates,
            "model_view_box": model_view_box,
            "attention_map": attention_map,
        }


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
