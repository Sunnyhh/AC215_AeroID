# AeroID
> **Harvard AC 215**: Tool-Augmented Aircraft Identification  
> **Team #100**: Allen Xu, Jeff Dai, Saurabh Saugar, Sunny Li

## Setup

All work for the current milestone happens on the `milestone2` branch. Leave `main` untouched until the milestone is submitted.

### 1. Prerequisites

- Git
- [uv](https://docs.astral.sh/uv/) 0.12 or newer (`curl -LsSf https://astral.sh/uv/install.sh | sh`, or `brew install uv`)
- Python 3.11 (uv installs it automatically if missing)

### 2. Clone and switch branch

```bash
git clone git@github.com:sunnyhh/aeroid.git
cd aeroid
git switch milestone2
```

### 3. Install dependencies

Each container under `src/` is its own uv project with its own `pyproject.toml`, `uv.lock`, and `.venv`. Install the one you are working on, for example the model container:

```bash
cd src/model
uv sync --locked
cd ../..
```

Run package entry points with `uv run` from inside that container's directory, e.g. `uv run python -m aeroid_model.<module>`.

### 4. Download the FGVC-Aircraft dataset

The dataset (about 2.75 GB) is not stored in git. You need the `fgvc-aircraft-2013b.tar.gz` archive, which you can get either way:

- **From Sunny (fastest):** the archive is shared in the team WhatsApp group. Save it to `~/Downloads/`.
- **From the source:** download it from the [FGVC-Aircraft page](https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft/):

  ```bash
  curl -L -o ~/Downloads/fgvc-aircraft-2013b.tar.gz \
    https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft/archives/fgvc-aircraft-2013b.tar.gz
  ```

Either way, extract it into `data/raw/` at the repository root:

```bash
mkdir -p data/raw
tar -xzf ~/Downloads/fgvc-aircraft-2013b.tar.gz -C data/raw
```

After extraction, `data/raw/fgvc-aircraft-2013b/data/images/` should contain 10,000 JPEGs. The whole `data/` directory is gitignored; generated files also go there.

The dataset is licensed for non-commercial research only. Do not redistribute the images or display them in the application.

### 5. Verify with the exploration notebook

Open `notebooks/01_fgvc_aircraft_exploration.ipynb` in VS Code or Jupyter and select `src/model/.venv/bin/python` as the kernel. Run all cells; they validate the labels, splits, and bounding boxes and confirm the torchvision loader works. From the terminal:

```bash
cd src/model
uv run jupyter lab ../../notebooks/01_fgvc_aircraft_exploration.ipynb
```

Notebooks are scratch space. Move anything reusable into the relevant `src/` package and clear outputs before committing.

### 6. Secrets

API keys go in a `.env` file at the repository root. It is gitignored. Never commit keys, model weights (`*.pt`, `*.pth`), or anything under `data/`.

## Running the Pipeline

## Repository Layout
