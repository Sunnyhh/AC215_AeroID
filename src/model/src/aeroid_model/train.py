"""Fine-tune a pretrained Vision Transformer on FGVC-Aircraft (variant level).

Reads the processed dataset written by the data pipeline container and records
its DATASET_VERSION so every run names the exact data it trained on. Each run
writes to <out-dir>/<model>_<timestamp>/:
  args.json     hyperparameters, device and dataset version
  classes.json  class index -> variant name
  metrics.json  per-epoch history and the best validation score
  best.pt       weights of the best epoch (by mean per-class accuracy)
"""

import argparse
import json
import os
import time
from pathlib import Path

import timm
import torch
from torch.utils.data import DataLoader, Subset
from torchvision.datasets import FGVCAircraft

from aeroid_model.data import preprocess, train_preprocess


def default_data_dir() -> Path:
    """$AEROID_DATA_DIR, else <repo>/data when run from a checkout, else ./data."""
    env = os.environ.get("AEROID_DATA_DIR")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        if (parent / "src" / "model" / "pyproject.toml").is_file():
            return parent / "data"
    return Path.cwd() / "data"


def pick_device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def read_dataset_version(data_dir: Path) -> dict | None:
    path = data_dir / "DATASET_VERSION.json"
    return json.loads(path.read_text()) if path.is_file() else None


def build_loaders(args):
    train_ds = FGVCAircraft(root=args.data_dir, split="train", annotation_level="variant",
                            download=False, transform=train_preprocess)
    val_ds = FGVCAircraft(root=args.data_dir, split="val", annotation_level="variant",
                          download=False, transform=preprocess)
    classes = train_ds.classes

    if args.limit:
        # Seeded random subset so a smoke test still touches many classes.
        gen = torch.Generator().manual_seed(args.seed)
        train_ds = Subset(train_ds, torch.randperm(len(train_ds), generator=gen)[:args.limit].tolist())
        val_ds = Subset(val_ds, torch.randperm(len(val_ds), generator=gen)[:args.limit].tolist())

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              num_workers=args.workers, drop_last=True)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False,
                            num_workers=args.workers)
    return train_loader, val_loader, classes


def build_model(args, num_classes, device):
    model = timm.create_model(args.model, pretrained=True, num_classes=num_classes)
    if args.freeze_backbone:
        for p in model.parameters():
            p.requires_grad = False
        for p in model.head.parameters():
            p.requires_grad = True
    return model.to(device)


@torch.no_grad()
def evaluate(model, loader, device, num_classes):
    """Return (mean per-class accuracy, overall accuracy, mean loss)."""
    model.eval()
    correct = torch.zeros(num_classes)
    total = torch.zeros(num_classes)
    loss_sum = 0.0
    for x, y in loader:
        logits = model(x.to(device))
        loss_sum += torch.nn.functional.cross_entropy(logits, y.to(device), reduction="sum").item()
        pred = logits.argmax(1).cpu()
        for c in y.unique():
            mask = y == c
            total[c] += mask.sum()
            correct[c] += (pred[mask] == c).sum()
    seen = total > 0
    mean_per_class = (correct[seen] / total[seen]).mean().item()
    overall = (correct.sum() / total.sum()).item()
    return mean_per_class, overall, loss_sum / total.sum().item()


def train(args):
    torch.manual_seed(args.seed)
    device = pick_device()
    dataset_version = read_dataset_version(args.data_dir)
    if dataset_version is None:
        print(f"WARNING: no DATASET_VERSION.json in {args.data_dir}; run the data pipeline "
              "first so this run can record which data it used")
    train_loader, val_loader, classes = build_loaders(args)
    model = build_model(args, len(classes), device)

    # Two learning rates: small for the pretrained backbone, 10x for the fresh head.
    head_ids = {id(p) for p in model.head.parameters()}
    backbone = [p for p in model.parameters() if id(p) not in head_ids and p.requires_grad]
    groups = [{"params": list(model.head.parameters()), "lr": args.lr * 10}]
    if backbone:
        groups.append({"params": backbone, "lr": args.lr})
    optimizer = torch.optim.AdamW(groups, weight_decay=0.05)

    # Linear warm-up over the first 10% of steps, then cosine decay to near zero.
    total_steps = args.epochs * len(train_loader)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=[g["lr"] for g in groups], total_steps=total_steps,
        pct_start=0.1, anneal_strategy="cos")
    loss_fn = torch.nn.CrossEntropyLoss(label_smoothing=0.1)

    run_dir = args.out_dir / f"{args.model}_{time.strftime('%Y%m%d-%H%M%S')}"
    run_dir.mkdir(parents=True, exist_ok=True)
    run_info = {
        **{k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
        "device": str(device),
        "torch_version": torch.__version__,
        "timm_version": timm.__version__,
        "dataset_version": dataset_version and dataset_version["version_id"],
        "dataset": dataset_version,
    }
    (run_dir / "classes.json").write_text(json.dumps(classes, indent=2))
    (run_dir / "args.json").write_text(json.dumps(run_info, indent=2))
    print(json.dumps({"event": "run_start", "device": str(device), "model": args.model,
                      "dataset_version": run_info["dataset_version"],
                      "train_batches": len(train_loader), "run_dir": str(run_dir)}))

    history, best = [], -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        t0, seen, loss_sum = time.time(), 0, 0.0
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            loss = loss_fn(model(x), y)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            seen += y.numel()
            loss_sum += loss.item() * y.numel()
        train_time = time.time() - t0

        mean_pc, overall, val_loss = evaluate(model, val_loader, device, len(classes))
        record = {"event": "epoch", "epoch": epoch, "train_loss": loss_sum / seen,
                  "val_loss": val_loss, "val_mean_per_class_acc": mean_pc,
                  "val_acc": overall, "img_per_sec": seen / train_time}
        history.append(record)
        print(json.dumps(record))

        if mean_pc > best:
            best = mean_pc
            torch.save(model.state_dict(), run_dir / "best.pt")

    (run_dir / "metrics.json").write_text(json.dumps(
        {"best_val_mean_per_class_acc": best, "dataset_version": run_info["dataset_version"],
         "history": history}, indent=2))
    print(json.dumps({"event": "run_end", "best_val_mean_per_class_acc": best,
                      "run_dir": str(run_dir)}))
    return best


def main():
    data_dir = default_data_dir()
    parser = argparse.ArgumentParser(description="Fine-tune a ViT on FGVC-Aircraft")
    parser.add_argument("--model", default="vit_small_patch16_224.augreg_in21k_ft_in1k")
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=5e-5,
                        help="Backbone learning rate; the new head trains at 10x this")
    parser.add_argument("--data-dir", type=Path, default=data_dir / "processed",
                        help="Directory containing fgvc-aircraft-2013b/ and DATASET_VERSION.json "
                             "(default: $AEROID_DATA_DIR/processed)")
    parser.add_argument("--out-dir", type=Path, default=data_dir / "runs",
                        help="Where weights, class list and metrics are written")
    parser.add_argument("--limit", type=int, default=0,
                        help="Use only N random images per split for a smoke test (0 = all)")
    parser.add_argument("--freeze-backbone", action="store_true",
                        help="Linear probe: train only the classification head")
    parser.add_argument("--workers", type=int, default=4,
                        help="DataLoader worker processes")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    train(args)


if __name__ == "__main__":
    main()
