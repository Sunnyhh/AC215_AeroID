"""AeroID backend API.

MS2 skeleton: /predict returns a STUB response in the final response shape
(the "contract"). When the model, OCR and registry services are ready, only
`run_pipeline` changes; the frontend and the response shape stay the same.
"""

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

STATIC_DIR = Path(__file__).parent / "static"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}

app = FastAPI(title="AeroID API", version="0.1.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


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


# ---------- Pipeline (stub for MS2) ----------
def run_pipeline(image_bytes: bytes, filename: str) -> PredictResponse:
    """Placeholder for: ViT + OCR + registry lookup -> LLM final call.

    TODO (MS3+): replace each stub with a call to the real service.
    """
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


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/predict", response_model=PredictResponse)
async def predict(file: UploadFile = File(...)) -> PredictResponse:
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(415, "Please upload a JPEG, PNG or WebP image.")
    data = await file.read()
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image is larger than 10 MB.")
    return run_pipeline(data, file.filename or "upload")
