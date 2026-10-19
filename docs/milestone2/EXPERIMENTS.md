# Milestone 2: Experiment Log

Baseline vision model for AeroID: classify an aircraft photo into one of the **100 FGVC-Aircraft variants**.
Metric: **mean per-class accuracy on the validation split**, as computed by `evaluate()` in
`src/model/src/aeroid_model/train.py`. The test split is not used by `train.py` and is held out until
experiment choices are fixed.

| | |
|---|---|
| Dataset | FGVC-Aircraft 2013b, 10,000 images (train 3,334 / val 3,333 / test 3,333) |
| Dataset version | `c1448d92e744` (see `DATASET_VERSION.json`) |
| Preprocessing (data pipeline) | 20 px copyright banner cropped, resized to 320 px shortest side, JPEG q90 |
| Backbone | `vit_small_patch16_224.augreg_in21k_ft_in1k` (ViT-Small/16, 21.7 M parameters, pretrained) |
| Model input | 224 × 224 |

## Experiments

| # | Experiment | Trainable params | Epochs | Run with | Best val mean per-class acc |
|---|---|---|---|---|---|
| 0 | Pretrained ViT + untrained head (sanity check) | – | 0 | `notebooks/02_vit_finetune.ipynb`, Mac (MPS) | 0.8% (chance = 1%) |
| 1 | **Linear probe**: backbone frozen, head only | 38.5 K | 5 | `notebooks/02_vit_finetune.ipynb`, Mac (MPS) | **32.8%** |
| 2 | **Full fine-tune**: all layers | 21.7 M | 30 | `aeroid-model` (`train.py`), Colab GPU | **64.6%** (epoch 27) |
| – | Pipeline smoke test (checks the pipeline runs; not an experiment) | 21.7 M | 1 (64 images/split) | `make run`, laptop CPU | 1.0% (expected) |

Experiment 1 was run in the scratch notebook (plain cross-entropy, no augmentation, no LR schedule), while
Experiment 2 used the full `train.py` recipe below. The comparison is therefore indicative, not controlled.

### Experiment 1: linear probe (notebook)
AdamW (lr 1e-3) on the head only, plain cross-entropy, batch 32. Accuracy rose from 20.6% to 32.8% over
5 epochs and was still improving slowly.

### Experiment 2: full fine-tune (`train.py`, settings from `args.json`)
| Setting | Value |
|---|---|
| Optimizer | AdamW, weight decay 0.05 |
| Learning rate | 5e-5 backbone, 5e-4 head (10×); OneCycle: 10% linear warm-up, then cosine decay |
| Loss | Cross-entropy with label smoothing 0.1 (training); plain cross-entropy for validation loss |
| Gradient clipping | max norm 1.0 |
| Train augmentation | `RandomResizedCrop(224, scale=(0.35, 1.0))`, `RandomHorizontalFlip` |
| Eval transform | `Resize(256)` → `CenterCrop(224)` |
| Batch size / epochs | 32 / 30 |
| Checkpoint | `best.pt` saved at the epoch with the best val mean per-class accuracy |
| Seed / versions | 42 / torch 2.11.0+cu130, timm 1.0.30 |

Training curve (selected epochs, from `metrics.json`):

| Epoch | Train loss (smoothed) | Val loss | Val mean per-class acc |
|---|---|---|---|
| 1 | 4.75 | 4.35 | 3.9% |
| 3 | 2.96 | 2.27 | 39.5% |
| 5 | 1.91 | 1.69 | 51.7% |
| 10 | 1.17 | **1.47** (lowest) | 60.9% |
| 15 | 0.98 | 1.52 | 62.4% |
| 20 | 0.91 | 1.54 | 63.4% |
| 27 | 0.87 | 1.58 | **64.6%** (best, saved as `best.pt`) |
| 30 | 0.87 | 1.58 | 64.4% |

## Observations

1. **Fine-tuning the whole network roughly doubles accuracy** over the linear probe (64.6% vs 32.8%).
   Pretrained features alone do not separate near-identical variants such as the 737-800 and 737-900.
2. **Most of the gain comes early.** 60.9% by epoch 10; the last 20 epochs add under 4 points.
3. **Signs of overfitting after about epoch 10.** Validation loss is lowest at epoch 10 and then rises
   (1.47 → 1.58) while validation accuracy still creeps up: the model gets more confident on the images it
   gets wrong. (Train and validation losses are not directly comparable, because training loss includes
   label smoothing.)
4. **The eval crop may cut off parts of the aircraft.** Processed images are 432 × 320; `Resize(256)` +
   `CenterCrop(224)` keeps the centre 224 × 224 of a 346 × 256 image, dropping about a third of the width,
   which is often the nose or tail.
5. **Throughput** was about 97 images/s on the Colab GPU. A full run is practical there but slow on the
   CPU-only Docker image, which is why the container's default run is a smoke test.

## Proposed next iteration

*Proposed based on the results above; to be confirmed by the team.*

| Priority | Change | Why | How |
|---|---|---|---|
| 1 | **Controlled linear-probe baseline** | Make the Exp 1 vs Exp 2 comparison fair (same recipe and data) | `aeroid-model --freeze-backbone` (already supported) |
| 2 | **Keep the whole aircraft at eval time** (resize without centre crop, or pad to square) | Observation 4 | Change the eval transform in `data.py` |
| 3 | **Higher input resolution** (384 px backbone) | Variant differences are small details | Re-run preprocessing with `--shortest-side 384` (already supported) and a 384 px ViT |
| 4 | **Stronger augmentation** (e.g. RandAugment, random erasing) | Targets the overfitting after epoch 10; current augmentation is crop + flip only | Add to `train_preprocess` |
| 5 | **Shorter schedule** (~15 epochs) | Nearly all gain is reached by epoch 15; halves GPU time per experiment | `--epochs 15` |
| 6 | **Error analysis**: per-class accuracy and confusion matrix | Find which variants get confused; informs augmentation and the OCR + registry cross-check | Load `best.pt` + `classes.json` |
| 7 | **One final test-set evaluation** once choices are fixed | Unbiased final number | New evaluation script |

## Reproduce

```bash
make run                                                         # pipeline + 1-epoch smoke test (CPU)
make train                                                       # Experiment 2 settings in Docker (CPU, slow)
cd src/model && uv run aeroid-model --epochs 30 --batch-size 32  # native; uses CUDA or MPS if available
cd src/model && uv run aeroid-model --freeze-backbone            # linear probe (next iteration #1)
```

Artifacts for Experiment 2 are `args.json` and `metrics.json` in this folder. `pipeline_run.log` comes from
the smoke-test run, not from Experiment 2.
