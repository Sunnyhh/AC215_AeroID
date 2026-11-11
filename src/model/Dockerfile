# AeroID model: fine-tune a ViT on the processed FGVC-Aircraft data.
#
# One Dockerfile, two images, chosen by the TORCH_EXTRA build argument:
#   cpu    (default) small CPU-only torch, for docker compose on a laptop
#   cu126  CUDA 12.6 torch for the Vertex AI training job on a T4
#
# Build (local, CPU):  docker build -t aeroid/model src/model
# Build (GPU, x86):    make gcp-build-model-gpu TAG=v3   (Cloud Build, see cloudbuild.yaml)
# Run:                 docker run --rm -v "$PWD/data:/data" aeroid/model --epochs 1 --limit 64
#
# The base image is NVIDIA's, not python-slim: it sets NVIDIA_VISIBLE_DEVICES,
# NVIDIA_DRIVER_CAPABILITIES and LD_LIBRARY_PATH, which is what makes the host
# GPU driver visible inside the container on Vertex AI. Without them the first
# T4 job silently trained on CPU. The CUDA libraries torch needs come from the
# torch wheels themselves, so the small "base" flavour is enough.
FROM nvidia/cuda:12.6.3-base-ubuntu22.04

ARG TORCH_EXTRA=cpu

COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /uvx /bin/

ENV UV_PYTHON=3.11 \
    UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PYTHONUNBUFFERED=1 \
    AEROID_DATA_DIR=/data \
    AEROID_CACHE_DIR=/tmp/aeroid \
    HF_HOME=/root/.cache/huggingface

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && uv python install 3.11

WORKDIR /app

# Install third-party dependencies first so this layer is cached across code edits.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev --extra ${TORCH_EXTRA}

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --extra ${TORCH_EXTRA}

ENV PATH="/app/.venv/bin:$PATH"
VOLUME ["/data", "/root/.cache/huggingface"]
ENTRYPOINT ["aeroid-model"]
CMD ["--help"]
