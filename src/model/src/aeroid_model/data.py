"""Image transforms and dataset helpers shared by notebooks, training and evaluation.

The training script reads the *processed* dataset produced by the data pipeline
container (data/processed/), whose images already have the 20-pixel copyright
banner removed and are downscaled to a 320-pixel shortest side. The transforms
below therefore do not crop the banner. Use `raw_preprocess` / `raw_train_preprocess`
when pointing a notebook directly at data/raw/.

Two evaluation modes (selected with --eval-mode):
  crop    Resize(size * 256/224) + CenterCrop(size). The MS2 baseline.
  squash  Resize((size, size)). Keeps the whole aircraft at the cost of aspect
          ratio. Scored 4-6 points below crop in MS3 runs, kept for reference.

Two training augmentations (selected with --augment):
  basic   RandomResizedCrop + horizontal flip. The MS2 baseline.
  strong  basic + RandAugment + RandomErasing. +0.4 points over basic at 224 px
          and a much flatter validation-loss curve (MS3 run vit-s16-crop-strong-e30).

`size` is the model input resolution (--img-size); the module-level transform
objects are the 224 px versions for the notebooks.

Bounding boxes (--crop-to-box): FGVC-Aircraft annotates one aircraft box per
image. `BoxCrop` wraps a dataset so each image is cropped to its box (plus a
margin) before the transform above runs. The boxes come from the processed
manifest.csv, which stores the raw box together with raw and processed image
sizes, so the box is rescaled here and the data pipeline is untouched.

Keeping this in an importable module (rather than a notebook cell) lets
DataLoader worker processes pickle the transforms on macOS.
"""

import csv
from pathlib import Path

from torch.utils.data import Dataset
from torchvision import transforms

BANNER_HEIGHT = 20  # copyright strip at the bottom of every raw FGVC-Aircraft image
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
IMAGE_SIZE = 224

_to_tensor = [transforms.ToTensor(), transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD)]


def remove_footer(image):
    """Crop the 20-pixel copyright banner from the bottom of a raw PIL image."""
    return image.crop((0, 0, image.width, image.height - BANNER_HEIGHT))


def eval_transform(mode: str, size: int = IMAGE_SIZE):
    if mode == "crop":
        return transforms.Compose([
            transforms.Resize(round(size * 256 / 224)),
            transforms.CenterCrop(size),
            *_to_tensor,
        ])
    if mode == "squash":
        return transforms.Compose([transforms.Resize((size, size)), *_to_tensor])
    raise ValueError(f"unknown eval mode {mode!r}")


def train_transform(kind: str, size: int = IMAGE_SIZE):
    if kind == "basic":
        return transforms.Compose([
            transforms.RandomResizedCrop(size, scale=(0.35, 1.0)),
            transforms.RandomHorizontalFlip(),
            *_to_tensor,
        ])
    if kind == "strong":
        return transforms.Compose([
            transforms.RandomResizedCrop(size, scale=(0.35, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.RandAugment(num_ops=2, magnitude=9),
            *_to_tensor,
            transforms.RandomErasing(p=0.25),
        ])
    raise ValueError(f"unknown augmentation {kind!r}")


EVAL_MODES = ("crop", "squash")
AUGMENTATIONS = ("basic", "strong")

# 224 px versions, used by the notebooks.
preprocess = eval_transform("crop")
squash_preprocess = eval_transform("squash")
train_preprocess = train_transform("basic")
strong_train_preprocess = train_transform("strong")
EVAL_TRANSFORMS = {"crop": preprocess, "squash": squash_preprocess}
TRAIN_TRANSFORMS = {"basic": train_preprocess, "strong": strong_train_preprocess}

# Variants for raw images (banner still present).
raw_preprocess = transforms.Compose([transforms.Lambda(remove_footer), *preprocess.transforms])
raw_train_preprocess = transforms.Compose(
    [transforms.Lambda(remove_footer), *train_preprocess.transforms])


def load_boxes(data_dir: Path) -> dict[str, tuple[int, int, int, int]]:
    """image id -> aircraft box in *processed* pixel coordinates, from manifest.csv.

    The data pipeline removes the banner and then scales the image, so the raw
    box is scaled by width/raw_width horizontally and height/(raw_height - banner)
    vertically.
    """
    boxes = {}
    with open(Path(data_dir) / "manifest.csv", newline="") as f:
        for row in csv.DictReader(f):
            sx = int(row["width"]) / int(row["raw_width"])
            sy = int(row["height"]) / (int(row["raw_height"]) - BANNER_HEIGHT)
            boxes[row["image_id"]] = (
                round(int(row["xmin"]) * sx), round(int(row["ymin"]) * sy),
                round(int(row["xmax"]) * sx), round(int(row["ymax"]) * sy))
    return boxes


class BoxCrop(Dataset):
    """Crop each image of a torchvision FGVCAircraft dataset to its aircraft box.

    `margin` widens the box by that fraction of its width/height on every side so
    wingtips and the tail fin are kept. The wrapped dataset must have been built
    with transform=None; `transform` is applied after the crop.
    """

    def __init__(self, dataset, boxes, transform, margin: float = 0.1):
        self.dataset = dataset
        self.boxes = boxes
        self.transform = transform
        self.margin = margin
        self.classes = dataset.classes

    def __len__(self):
        return len(self.dataset)

    def __getitem__(self, i):
        image, label = self.dataset[i]
        image_id = Path(self.dataset._image_files[i]).stem
        x0, y0, x1, y1 = self.boxes[image_id]
        mx, my = self.margin * (x1 - x0), self.margin * (y1 - y0)
        box = (max(0, round(x0 - mx)), max(0, round(y0 - my)),
               min(image.width, round(x1 + mx)), min(image.height, round(y1 + my)))
        if box[2] - box[0] >= 16 and box[3] - box[1] >= 16:
            image = image.crop(box)
        return self.transform(image), label
