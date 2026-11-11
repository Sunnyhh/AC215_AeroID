"""One-time evaluation of a finished training run.

Loads <run>/best.pt, scores the requested splits (val and, once, test), and writes
<run>/eval.json with per-split accuracy, the worst classes and the most confused
variant pairs. The confusion list is what the OCR + registry cross-check targets.

    aeroid-model-eval --run-dir gs://ac215-aeroid-data/runs/<run-name> --wandb

--run-dir and --data-dir accept local paths or gs:// URIs. With --wandb, the
results are attached to the run's existing W&B entry (found via <run>/wandb.json).
"""

import argparse
import json
import os
from pathlib import Path

import timm
import torch
from torch.utils.data import DataLoader

from aeroid_model import gcs
from aeroid_model.data import eval_transform
from aeroid_model.train import (default_cache_dir, evaluate, make_dataset, pick_device,
                                resolve_data_dir, wandb_login)


def resolve_run_dir(run_dir: str, cache_dir: Path) -> Path:
    if gcs.is_gcs(run_dir):
        local = cache_dir / "eval" / run_dir.rstrip("/").rsplit("/", 1)[-1]
        return gcs.download_prefix(run_dir, local)
    return Path(run_dir)


def confusions(result, classes, top=15):
    """Most frequent (true, predicted) pairs, excluding correct predictions."""
    counts = {}
    for t, p in zip(result["targets"], result["preds"]):
        if t != p:
            counts[(t, p)] = counts.get((t, p), 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])[:top]
    return [{"true": classes[t], "pred": classes[p], "count": n} for (t, p), n in ranked]


def worst_classes(result, classes, top=15):
    accs = [(c / t if t else None, i) for i, (c, t) in
            enumerate(zip(result["per_class_correct"], result["per_class_total"]))]
    ranked = sorted((a for a in accs if a[0] is not None))[:top]
    return [{"variant": classes[i], "acc": acc, "n": int(result["per_class_total"][i])}
            for acc, i in ranked]


def main():
    parser = argparse.ArgumentParser(description="Evaluate a finished AeroID run")
    parser.add_argument("--run-dir", required=True,
                        help="Run folder (local or gs://) holding best.pt, args.json, classes.json")
    parser.add_argument("--data-dir", default=None,
                        help="Processed dataset (local or gs://); default: the run's data_dir")
    parser.add_argument("--splits", nargs="+", default=["val", "test"],
                        choices=["train", "val", "test"])
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--cache-dir", type=Path, default=default_cache_dir())
    parser.add_argument("--wandb", action="store_true",
                        help="Attach results to the run's W&B entry")
    args = parser.parse_args()

    device = pick_device()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    run_dir = resolve_run_dir(args.run_dir, args.cache_dir)
    run_args = json.loads((run_dir / "args.json").read_text())
    classes = json.loads((run_dir / "classes.json").read_text())
    data_dir = resolve_data_dir(args.data_dir or run_args["data_dir"], args.cache_dir)

    # Older runs (before --img-size / --crop-to-box) fall back to 224 px, no box crop.
    img_size = run_args.get("img_size", 224)
    crop_to_box = run_args.get("crop_to_box", False)
    model = timm.create_model(run_args["model"], pretrained=False, num_classes=len(classes),
                              img_size=img_size)
    model.load_state_dict(torch.load(run_dir / "best.pt", map_location="cpu"))
    model.to(device)
    transform = eval_transform(run_args.get("eval_mode", "crop"), img_size)

    report = {"run_name": run_args.get("run_name"), "run_uri": run_args.get("run_uri", args.run_dir),
              "model": run_args["model"], "dataset_version": run_args.get("dataset_version"),
              "eval_mode": run_args.get("eval_mode", "crop"), "img_size": img_size,
              "crop_to_box": crop_to_box, "train_split": run_args.get("train_split", "train"),
              "device": str(device), "splits": {}}
    for split in args.splits:
        ds = make_dataset(data_dir, split, transform, crop_to_box)
        loader = DataLoader(ds, batch_size=args.batch_size, shuffle=False,
                            num_workers=args.workers, pin_memory=device.type == "cuda")
        result = evaluate(model, loader, device, len(classes), amp=device.type == "cuda")
        report["splits"][split] = {
            "n": result["n"], "mean_per_class_acc": result["mean_per_class_acc"],
            "acc": result["acc"], "loss": result["loss"],
            "worst_classes": worst_classes(result, classes),
            "top_confusions": confusions(result, classes),
        }
        print(json.dumps({"event": "eval", "split": split, "n": result["n"],
                          "mean_per_class_acc": result["mean_per_class_acc"],
                          "acc": result["acc"], "loss": result["loss"]}))

    (run_dir / "eval.json").write_text(json.dumps(report, indent=2))
    if gcs.is_gcs(args.run_dir):
        gcs.upload_file(run_dir / "eval.json", f"{args.run_dir.rstrip('/')}/eval.json")

    if args.wandb:
        info_path = run_dir / "wandb.json"
        if not info_path.is_file():
            raise SystemExit(f"{info_path} not found; the training run was not logged to W&B")
        info = json.loads(info_path.read_text())
        wandb = wandb_login()
        run = wandb.init(id=info["id"], project=info["project"], entity=info["entity"],
                         resume="must", dir=str(args.cache_dir))
        for split, s in report["splits"].items():
            run.summary[f"{split}_mean_per_class_acc"] = s["mean_per_class_acc"]
            run.summary[f"{split}_acc"] = s["acc"]
            run.summary[f"{split}_loss"] = s["loss"]
        val = report["splits"].get("val")
        if val:
            run.log({"val_top_confusions": wandb.Table(
                columns=["true", "pred", "count"],
                data=[[c["true"], c["pred"], c["count"]] for c in val["top_confusions"]])})
        run.finish()
    print(json.dumps({"event": "eval_end", "eval_json": str(run_dir / "eval.json")}))


if __name__ == "__main__":
    main()
