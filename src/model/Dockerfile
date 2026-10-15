# AeroID model: fine-tune a ViT on the processed FGVC-Aircraft data.
# Build:  docker build -t aeroid/model src/model
# Run:    docker run --rm -v "$PWD/data:/data" aeroid/model --epochs 1 --limit 64
# Linux resolves torch/torchvision to CPU-only wheels (see pyproject.toml).
FROM ghcr.io/astral-sh/uv:0.12.10-python3.11-trixie-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    AEROID_DATA_DIR=/data \
    HF_HOME=/root/.cache/huggingface

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH"
VOLUME ["/data", "/root/.cache/huggingface"]
ENTRYPOINT ["aeroid-model"]
CMD ["--help"]
