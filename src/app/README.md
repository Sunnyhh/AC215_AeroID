# aeroid-app

Web app for AeroID (MS2 deliverable #5): a FastAPI backend and a simple upload page.

**Status:** skeleton. `/predict` returns a **stub** response in the final response
shape. The real ViT + OCR + registry + LLM pipeline will replace `run_pipeline()`
in `src/aeroid_app/api.py` without changing the frontend.

## Run locally

```bash
cd src/app
uv sync
uv run aeroid-app        # http://localhost:8000
```

## Run with Docker

```bash
cd src/app
docker build -t aeroid-app .
docker run --rm -p 8000:8000 aeroid-app
```

Open http://localhost:8000, choose an aircraft photo, click **Identify aircraft**.

## Tests

```bash
uv run pytest
```

## API

| Method | Path       | Description                              |
|--------|------------|------------------------------------------|
| GET    | `/`        | Upload page                              |
| GET    | `/health`  | Health check → `{"status": "ok"}`        |
| POST   | `/predict` | Multipart `file` (JPEG/PNG/WebP, ≤10 MB) |
| GET    | `/docs`    | Interactive API docs (Swagger UI)        |

Example `/predict` response:

```json
{
  "filename": "plane.jpg",
  "is_stub": true,
  "vit": {"variant": "737-800", "family": "Boeing 737", "manufacturer": "Boeing", "confidence": 0.87},
  "ocr": {"registration": "N12345"},
  "registry": {"aircraft_type": "Boeing 737-800", "matches_vit": true},
  "final": {"aircraft_type": "Boeing 737-800", "reasoning": "..."}
}
```

`ocr.registration` and `registry.aircraft_type` are `null` when the registration
isn't readable or isn't in the registry; the ViT always answers.
`vit` uses FGVC-Aircraft's three label levels (variant, family, manufacturer).

Note for the real model: FGVC images have a 20-pixel copyright banner that the
training code crops off. User uploads don't, so the app must **not** crop it.

## Wireframe

See [`docs/app_wireframe.md`](../../docs/app_wireframe.md).
