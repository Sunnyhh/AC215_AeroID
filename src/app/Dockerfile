# AeroID app: FastAPI backend + upload UI (MS2 #5, ViT wired in MS3).
# Build:  docker build -t aeroid/app src/app
# Run:    docker run --rm -p 8000:8000 aeroid/app   (or: make app)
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

# Fetch the OCR model files now, so the running service never downloads anything.
RUN /app/.venv/bin/python -c "from rapidocr import RapidOCR; RapidOCR()"

ENV PATH="/app/.venv/bin:$PATH" \
    PORT=8000 \
    AEROID_OCR_PROVIDER=rapidocr \
    AEROID_REGISTRY_PROVIDER=opensky
EXPOSE 8000
ENTRYPOINT ["aeroid-app"]
