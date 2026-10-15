"""Image transforms shared by notebooks and training scripts.

The training script reads the *processed* dataset produced by the data pipeline
container (data/processed/), whose images already have the 20-pixel copyright
banner removed and are downscaled to a 320-pixel shortest side. The transforms
below therefore do not crop. Use `raw_preprocess` / `raw_train_preprocess` when
pointing a notebook directly at data/raw/.

Keeping this in an importable module (rather than a notebook cell) lets
DataLoader worker processes pickle the transforms on macOS.
"""

from torchvision import transforms

BANNER_HEIGHT = 20  # copyright strip at the bottom of every raw FGVC-Aircraft image
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def remove_footer(image):
    """Crop the 20-pixel copyright banner from the bottom of a raw PIL image."""
    return image.crop((0, 0, image.width, image.height - BANNER_HEIGHT))


preprocess = transforms.Compose([
    transforms.Resize(256),
    transforms.CenterCrop(224),
    transforms.ToTensor(),
    transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
])

train_preprocess = transforms.Compose([
    transforms.RandomResizedCrop(224, scale=(0.35, 1.0)),
    transforms.RandomHorizontalFlip(),
    transforms.ToTensor(),
    transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
])

# Variants for raw images (banner still present).
raw_preprocess = transforms.Compose([transforms.Lambda(remove_footer), *preprocess.transforms])
raw_train_preprocess = transforms.Compose(
    [transforms.Lambda(remove_footer), *train_preprocess.transforms])
