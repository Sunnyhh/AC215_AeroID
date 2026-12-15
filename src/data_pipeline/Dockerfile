# AeroID data pipeline: ingest + preprocess FGVC-Aircraft.
# Build:  docker build -t aeroid/data-pipeline src/data_pipeline
# Run:    docker run --rm -v "$PWD/data:/data" -e AEROID_DATA_DIR=/data aeroid/data-pipeline run
FROM ghcr.io/astral-sh/uv:0.12.10-python3.11-trixie-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    AEROID_DATA_DIR=/data

WORKDIR /app

# Install third-party dependencies first so this layer is cached across code edits.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH"
VOLUME ["/data"]
ENTRYPOINT ["aeroid-data-pipeline"]
CMD ["run"]
