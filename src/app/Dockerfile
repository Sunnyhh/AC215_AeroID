# AeroID app: API and UI skeleton (placeholder until the app step).
# Build:  docker build -t aeroid/app src/app
# Run:    docker run --rm aeroid/app
FROM ghcr.io/astral-sh/uv:0.12.10-python3.11-trixie-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    AEROID_DATA_DIR=/data

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

ENV PATH="/app/.venv/bin:$PATH"
ENTRYPOINT ["aeroid-app"]
