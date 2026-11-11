"""Fine-tune a pretrained Vision Transformer on FGVC-Aircraft (variant level).

Reads the processed dataset written by the data pipeline container and records
its DATASET_VERSION so every run names the exact data it trained on. Each run
writes to <out-dir>/<run-name>/:
  args.json     hyperparameters, device and dataset version
  classes.json  class index -> variant name
  metrics.json  per-epoch history and the best validation score (rewritten every epoch)
  best.pt       weights of the best epoch (by mean per-class accuracy)
  wandb.json    id and URL of the Weights & Biases run, when --wandb is on

--data-dir and --out-dir accept local paths or gs:// URIs. A gs:// dataset is
copied to --cache-dir before training and a gs:// out-dir receives the run folder
when training ends, so the same command runs on a laptop, in Docker and as a
Vertex AI custom job.

With --wandb, the run's config, per-epoch metrics and best.pt (as a model
artifact) are logged to Weights & Biases. The API key comes from $WANDB_API_KEY,
or is read from Secret Manager when $WANDB_SECRET names a secret.
"""

import argparse
import contextlib
import json
import math
import os
import time
from pathlib import Path

import timm
import torch
from torch.utils.data import DataLoader, Subset
from torchvision.datasets import FGVCAircraft

from aeroid_model import gcs
from aeroid_model.data import (AUGMENTATIONS, EVAL_MODES, BoxCrop, eval_transform, load_boxes,
                               train_transform)


def default_data_dir() -> Path:
    """$AEROID_DATA_DIR, else <repo>/data when run from a checkout, else ./data."""
    env = os.environ.get("AEROID_DATA_DIR")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        if (parent / "src" / "model" / "pyproject.toml").is_file():
            return parent / "data"
    return Path.cwd() / "data"


def default_cache_dir() -> Path:
    return Path(os.environ.get("AEROID_CACHE_DIR", "/tmp/aeroid"))


def pick_device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def autocast(device, enabled):
    """fp16 autocast on CUDA when enabled; a no-op elsewhere."""
    if enabled and device.type == "cuda":
        return torch.autocast(device_type="cuda", dtype=torch.float16)
    return contextlib.nullcontext()


def read_dataset_version(data_dir: Path) -> dict | None:
    path = data_dir / "DATASET_VERSION.json"
    return json.loads(path.read_text()) if path.is_file() else None


def resolve_data_dir(data_dir: str, cache_dir: Path) -> Path:
    """Return a local directory for `data_dir`, downloading it first if it is gs://."""
    if gcs.is_gcs(data_dir):
        local = cache_dir / "processed"
        print(json.dumps({"event": "download", "src": data_dir, "dst": str(local)}))
        return gcs.download_prefix(data_dir, local)
    return Path(data_dir)


def make_dataset(data_dir: Path, split: str, transform, crop_to_box: bool, boxes=None):
    """FGVCAircraft split with `transform`, optionally cropped to the aircraft box first."""
    if not crop_to_box:
        return FGVCAircraft(root=data_dir, split=split, annotation_level="variant",
                            download=False, transform=transform)
    raw = FGVCAircraft(root=data_dir, split=split, annotation_level="variant", download=False)
    return BoxCrop(raw, boxes if boxes is not None else load_boxes(data_dir), transform)


def build_loaders(args, data_dir: Path, device):
    boxes = load_boxes(data_dir) if args.crop_to_box else None
    train_ds = make_dataset(data_dir, args.train_split, train_transform(args.augment, args.img_size),
                            args.crop_to_box, boxes)
    val_ds = make_dataset(data_dir, "val", eval_transform(args.eval_mode, args.img_size),
                          args.crop_to_box, boxes)
    classes = train_ds.classes

    if args.limit:
        # Seeded random subset so a smoke test still touches many classes.
        gen = torch.Generator().manual_seed(args.seed)
        train_ds = Subset(train_ds, torch.randperm(len(train_ds), generator=gen)[:args.limit].tolist())
        val_ds = Subset(val_ds, torch.randperm(len(val_ds), generator=gen)[:args.limit].tolist())

    loader_kw = {"num_workers": args.workers, "pin_memory": device.type == "cuda",
                 "persistent_workers": args.workers > 0}
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              drop_last=True, **loader_kw)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, **loader_kw)
    return train_loader, val_loader, classes


def build_model(args, num_classes, device):
    # img_size lets a checkpoint be fine-tuned at another resolution (timm resamples
    # the position embeddings); drop_path_rate is stochastic depth, 0 = off.
    model = timm.create_model(args.model, pretrained=True, num_classes=num_classes,
                              img_size=args.img_size, drop_path_rate=args.drop_path)
    if args.freeze_backbone:
        for p in model.parameters():
            p.requires_grad = False
        for p in model.head.parameters():
            p.requires_grad = True
    return model.to(device)


@torch.no_grad()
def evaluate(model, loader, device, num_classes, amp=False):
    """Score a split. Returns mean per-class accuracy, overall accuracy, mean loss,
    per-class counts and the raw predictions (for confusion analysis)."""
    model.eval()
    correct = torch.zeros(num_classes)
    total = torch.zeros(num_classes)
    loss_sum = 0.0
    preds, targets = [], []
    for x, y in loader:
        with autocast(device, amp):
            logits = model(x.to(device, non_blocking=True))
        loss_sum += torch.nn.functional.cross_entropy(
            logits.float(), y.to(device), reduction="sum").item()
        pred = logits.argmax(1).cpu()
        total += torch.bincount(y, minlength=num_classes).float()
        correct += torch.bincount(y[pred == y], minlength=num_classes).float()
        preds.extend(pred.tolist())
        targets.extend(y.tolist())
    seen = total > 0
    return {
        "mean_per_class_acc": (correct[seen] / total[seen]).mean().item(),
        "acc": (correct.sum() / total.sum()).item(),
        "loss": loss_sum / total.sum().item(),
        "n": int(total.sum().item()),
        "per_class_correct": correct.tolist(),
        "per_class_total": total.tolist(),
        "preds": preds,
        "targets": targets,
    }


def wandb_login():
    """Log in with $WANDB_API_KEY, or the Secret Manager secret named by $WANDB_SECRET."""
    import wandb
    key = os.environ.get("WANDB_API_KEY")
    if not key and os.environ.get("WANDB_SECRET"):
        key = gcs.resolve_secret(os.environ["WANDB_SECRET"])
    # With no key, wandb.login() falls back to the credentials saved by `wandb login`
    # on this machine (~/.netrc) and raises if there are none.
    if not wandb.login(key=key):
        raise SystemExit("--wandb needs `wandb login`, WANDB_API_KEY, or "
                         "WANDB_SECRET=projects/<project>/secrets/<name>")
    return wandb


def init_wandb(args, run_name, run_info, run_dir):
    wandb = wandb_login()
    run = wandb.init(project=args.wandb_project, entity=args.wandb_entity, name=run_name,
                     config=run_info, job_type="train", dir=str(args.cache_dir))
    (run_dir / "wandb.json").write_text(json.dumps(
        {"id": run.id, "url": run.url, "project": run.project, "entity": run.entity}, indent=2))
    print(json.dumps({"event": "wandb", "url": run.url}))
    return run


def train(args):
    torch.manual_seed(args.seed)
    device = pick_device()
    if args.require_cuda and device.type != "cuda":
        raise SystemExit(
            f"--require-cuda: no GPU visible to torch (device={device}, "
            f"torch={torch.__version__}, cuda_built={torch.version.cuda}). "
            "Stopping before training so a misconfigured job does not run for hours on CPU."
        )
    use_amp = args.amp and device.type == "cuda"
    args.cache_dir.mkdir(parents=True, exist_ok=True)

    data_dir = resolve_data_dir(args.data_dir, args.cache_dir)
    dataset_version = read_dataset_version(data_dir)
    if dataset_version is None:
        print(f"WARNING: no DATASET_VERSION.json in {data_dir}; run the data pipeline "
              "first so this run can record which data it used")
    train_loader, val_loader, classes = build_loaders(args, data_dir, device)
    model = build_model(args, len(classes), device)

    # Two learning rates: small for the pretrained backbone, 10x for the fresh head.
    head_ids = {id(p) for p in model.head.parameters()}
    backbone = [p for p in model.parameters() if id(p) not in head_ids and p.requires_grad]
    groups = [{"params": list(model.head.parameters()), "lr": args.lr * 10}]
    if backbone:
        groups.append({"params": backbone, "lr": args.lr})
    optimizer = torch.optim.AdamW(groups, weight_decay=0.05)

    # Linear warm-up over the first 10% of optimizer steps, then cosine decay to near
    # zero. With --accum N, one optimizer step covers N batches.
    steps_per_epoch = math.ceil(len(train_loader) / args.accum)
    total_steps = args.epochs * steps_per_epoch
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=[g["lr"] for g in groups], total_steps=total_steps,
        pct_start=0.1, anneal_strategy="cos")
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)
    loss_fn = torch.nn.CrossEntropyLoss(label_smoothing=0.1)

    run_name = args.run_name or f"{args.model}_{time.strftime('%Y%m%d-%H%M%S')}"
    out_uri = f"{args.out_dir.rstrip('/')}/{run_name}" if gcs.is_gcs(args.out_dir) else None
    run_dir = (args.cache_dir / "runs" if out_uri else Path(args.out_dir)) / run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    run_info = {
        **{k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        "run_name": run_name,
        "run_uri": out_uri or str(run_dir),
        "device": str(device),
        "amp": use_amp,
        "torch_version": torch.__version__,
        "timm_version": timm.__version__,
        "dataset_version": dataset_version and dataset_version["version_id"],
        "dataset": dataset_version,
    }
    (run_dir / "classes.json").write_text(json.dumps(classes, indent=2))
    (run_dir / "args.json").write_text(json.dumps(run_info, indent=2))
    wandb_run = init_wandb(args, run_name, run_info, run_dir) if args.wandb else None
    print(json.dumps({"event": "run_start", "device": str(device), "model": args.model,
                      "img_size": args.img_size, "train_split": args.train_split,
                      "crop_to_box": args.crop_to_box, "dataset_version": run_info["dataset_version"],
                      "train_batches": len(train_loader), "run_dir": str(run_dir),
                      "run_uri": run_info["run_uri"]}))
    if args.train_split == "trainval":
        print("NOTE: training on train+val; the per-epoch val score is on seen images and "
              "best.pt is the LAST epoch. Score the test split with aeroid-model-eval.")

    def write_metrics(history, best):
        (run_dir / "metrics.json").write_text(json.dumps(
            {"best_val_mean_per_class_acc": best, "dataset_version": run_info["dataset_version"],
             "run_name": run_name, "history": history}, indent=2))
        if out_uri:
            gcs.upload_file(run_dir / "metrics.json", f"{out_uri}/metrics.json")

    history, best = [], -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, seen, loss_sum = time.time(), 0, 0.0
        optimizer.zero_grad(set_to_none=True)
        for i, (x, y) in enumerate(train_loader, 1):
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            with autocast(device, use_amp):
                loss = loss_fn(model(x), y)
            scaler.scale(loss / args.accum).backward()
            if i % args.accum == 0 or i == len(train_loader):
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)
            seen += y.numel()
            loss_sum += loss.item() * y.numel()
        train_time = time.time() - t0

        val = evaluate(model, val_loader, device, len(classes), amp=use_amp)
        record = {"epoch": epoch, "train_loss": loss_sum / seen,
                  "val_loss": val["loss"], "val_mean_per_class_acc": val["mean_per_class_acc"],
                  "val_acc": val["acc"], "img_per_sec": seen / train_time,
                  "lr_backbone": scheduler.get_last_lr()[-1], "epoch_time_s": time.time() - t0}
        history.append(record)
        print(json.dumps({"event": "epoch", **record}))
        if wandb_run:
            wandb_run.log(record, step=epoch)

        # Keep the best val epoch; when val is part of the training data, keep the last one.
        if args.train_split == "trainval" or val["mean_per_class_acc"] > best:
            best = val["mean_per_class_acc"]
            torch.save(model.state_dict(), run_dir / "best.pt")
        write_metrics(history, best)

    if out_uri:
        gcs.upload_dir(run_dir, out_uri)
    if wandb_run:
        import wandb
        wandb_run.summary["best_val_mean_per_class_acc"] = best
        artifact = wandb.Artifact(
            name=f"aeroid-vit-{run_name.replace('.', '-')}", type="model",
            metadata={"best_val_mean_per_class_acc": best, "model": args.model,
                      "dataset_version": run_info["dataset_version"], "run_uri": run_info["run_uri"]})
        for name in ("best.pt", "classes.json", "args.json", "metrics.json"):
            artifact.add_file(str(run_dir / name))
        wandb_run.log_artifact(artifact)
        wandb_run.finish()
    print(json.dumps({"event": "run_end", "best_val_mean_per_class_acc": best,
                      "run_dir": str(run_dir), "run_uri": run_info["run_uri"]}))
    return best


def main():
    data_dir = default_data_dir()
    parser = argparse.ArgumentParser(description="Fine-tune a ViT on FGVC-Aircraft")
    parser.add_argument("--model", default="vit_small_patch16_224.augreg_in21k_ft_in1k")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=5e-5,
                        help="Backbone learning rate; the new head trains at 10x this")
    parser.add_argument("--data-dir", default=str(data_dir / "processed"),
                        help="Local dir or gs:// prefix containing fgvc-aircraft-2013b/ and "
                             "DATASET_VERSION.json (default: $AEROID_DATA_DIR/processed)")
    parser.add_argument("--out-dir", default=str(data_dir / "runs"),
                        help="Local dir or gs:// prefix that receives <run-name>/")
    parser.add_argument("--run-name", default=None,
                        help="Name of the run folder (default: <model>_<timestamp>)")
    parser.add_argument("--cache-dir", type=Path, default=default_cache_dir(),
                        help="Local scratch for gs:// downloads and run output before upload")
    parser.add_argument("--eval-mode", choices=EVAL_MODES, default="crop",
                        help="Validation transform: crop (MS2 baseline) or squash (whole aircraft)")
    parser.add_argument("--augment", choices=AUGMENTATIONS, default="basic",
                        help="Training augmentation: basic (MS2 baseline) or strong")
    parser.add_argument("--img-size", type=int, default=224,
                        help="Model input resolution; pick a --model pretrained near it")
    parser.add_argument("--train-split", choices=["train", "trainval"], default="train",
                        help="trainval = final model on train+val; best.pt is then the last epoch")
    parser.add_argument("--crop-to-box", action="store_true",
                        help="Crop images to the annotated aircraft box (+10%% margin) first")
    parser.add_argument("--drop-path", type=float, default=0.0,
                        help="Stochastic depth rate, e.g. 0.1 for ViT-B")
    parser.add_argument("--accum", type=int, default=1,
                        help="Gradient accumulation steps (effective batch = batch-size x accum)")
    parser.add_argument("--limit", type=int, default=0,
                        help="Use only N random images per split for a smoke test (0 = all)")
    parser.add_argument("--freeze-backbone", action="store_true",
                        help="Linear probe: train only the classification head")
    parser.add_argument("--no-amp", dest="amp", action="store_false",
                        help="Disable fp16 mixed precision on CUDA")
    parser.add_argument("--require-cuda", action="store_true",
                        help="Exit immediately if no CUDA GPU is visible (use on Vertex AI)")
    parser.add_argument("--workers", type=int, default=4,
                        help="DataLoader worker processes")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--wandb", action="store_true",
                        help="Log config, metrics and best.pt to Weights & Biases")
    parser.add_argument("--wandb-project", default=os.environ.get("WANDB_PROJECT", "aeroid"))
    parser.add_argument("--wandb-entity", default=os.environ.get("WANDB_ENTITY"),
                        help="W&B team or user (default: $WANDB_ENTITY, else your default entity)")
    args = parser.parse_args()
    train(args)


if __name__ == "__main__":
    main()
