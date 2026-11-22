"""AeroID backend API.

MS3: /predict runs the trained ViT from data/runs/ (see model.py). OCR, the registry
lookup and the LLM call are not connected yet, so those fields are null and the final
answer is the ViT's. When no trained run is available, /predict falls back to the MS2
stub (is_stub = true). The response shape (the "contract") is unchanged since MS2.

Monitoring: every request writes one JSON line to stdout (see log.py). On Cloud Run
these lines go to Cloud Logging automatically, with severity and searchable fields.
"""

import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from aeroid_app import contribute
from aeroid_app.log import log_event
from aeroid_app.model import get_predictor

STATIC_DIR = Path(__file__).parent / "static"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}



@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the model when the server starts, so the first user does not wait for it.
    Uvicorn only accepts traffic after this finishes, so Cloud Run sends no requests
    to an instance whose model is still loading."""
    start = time.perf_counter()
    predictor = get_predictor()
    log_event("model_loaded", model=predictor.run_name if predictor else "stub",
              load_ms=round((time.perf_counter() - start) * 1000))
    yield


app = FastAPI(title="AeroID API", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(contribute.router)  # /contribute: labelled photo uploads (see contribute.py)


# ---------- Response contract ----------
class VitResult(BaseModel):
    # FGVC-Aircraft label levels (see notebooks/01_fgvc_aircraft_exploration.ipynb)
    variant: str  # finest level, e.g. "737-800"
    family: str  # e.g. "Boeing 737"
    manufacturer: str  # e.g. "Boeing"
    confidence: float  # 0-1, for the variant prediction


class OcrResult(BaseModel):
    registration: str | None  # None when no registration is readable


class RegistryResult(BaseModel):
    aircraft_type: str | None  # None when not found in the registry
    matches_vit: bool | None


class FinalResult(BaseModel):
    aircraft_type: str
    reasoning: str


class PredictResponse(BaseModel):
    filename: str
    is_stub: bool
    vit: VitResult
    ocr: OcrResult
    registry: RegistryResult
    final: FinalResult


# ---------- Pipeline ----------
def run_pipeline(image_bytes: bytes, filename: str) -> PredictResponse:
    """ViT (real, MS3) -> OCR -> registry lookup -> LLM final call (not connected yet).

    Falls back to the stub when no trained model is available.
    """
    predictor = get_predictor()
    if predictor is None:
        return stub_response(filename)

    try:
        vit = predictor.predict(image_bytes)
    except (OSError, ValueError) as error:  # not a readable image (e.g. corrupted file)
        raise HTTPException(400, "Could not read the image.") from error

    name = vit["variant"]
    if vit["manufacturer"] != "unknown" and not name.startswith(vit["manufacturer"]):
        name = f"{vit['manufacturer']} {name}"
    return PredictResponse(
        filename=filename,
        is_stub=False,
        vit=VitResult(**vit),
        ocr=OcrResult(registration=None),  # OCR tool: next MS3 step
        registry=RegistryResult(aircraft_type=None, matches_vit=None),  # registry: next step
        final=FinalResult(
            aircraft_type=name,
            reasoning=f"ViT prediction only ({vit['confidence']:.0%} confidence); "
                      "OCR, registry and LLM are not connected yet.",
        ),
    )


def stub_response(filename: str) -> PredictResponse:
    """The MS2 placeholder answer, used when no trained model is available."""
    return PredictResponse(
        filename=filename,
        is_stub=True,
        vit=VitResult(
            variant="737-800", family="Boeing 737", manufacturer="Boeing", confidence=0.87
        ),
        ocr=OcrResult(registration="N12345"),
        registry=RegistryResult(aircraft_type="Boeing 737-800", matches_vit=True),
        final=FinalResult(
            aircraft_type="Boeing 737-800",
            reasoning="ViT prediction and registry lookup agree (stub response).",
        ),
    )


# ---------- Routes ----------
@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


# Pages that are planned but not built yet. They all serve the same "coming soon"
# page, which reads the address to say which feature it stands for. When a feature is
# built, give it its own route and page and remove its line here.
@app.get("/hangar", include_in_schema=False)
@app.get("/play", include_in_schema=False)
@app.get("/gallery", include_in_schema=False)
@app.get("/ask", include_in_schema=False)
def coming_soon() -> FileResponse:
    return FileResponse(STATIC_DIR / "soon.html")


@app.get("/health")
def health() -> dict:
    predictor = get_predictor()
    return {"status": "ok", "model": predictor.run_name if predictor else "stub"}


@app.post("/predict", response_model=PredictResponse)
async def predict(file: UploadFile = File(...)) -> PredictResponse:
    start = time.perf_counter()
    try:
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(415, "Please upload a JPEG, PNG or WebP image.")
        data = await file.read()
        if not data:
            raise HTTPException(400, "The uploaded file is empty.")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Image is larger than 10 MB.")
        result = run_pipeline(data, file.filename or "upload")
    except HTTPException as error:
        log_event("predict_rejected", severity="WARNING", status=error.status_code,
                  reason=error.detail, content_type=file.content_type)
        raise
    except Exception as error:  # unexpected bug: log it with severity ERROR, then return 500
        log_event("predict_failed", severity="ERROR", error=repr(error))
        raise
    log_event("prediction", latency_ms=round((time.perf_counter() - start) * 1000),
              is_stub=result.is_stub, variant=result.vit.variant,
              confidence=result.vit.confidence, image_bytes=len(data))
    return result
