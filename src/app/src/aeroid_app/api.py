"""AeroID backend API (Milestone 4).

Serves the modular aircraft identification pipeline (`/predict`), live system health
and stage readiness (`/health`), public aircraft coverage catalog (`/catalog`),
lightweight result feedback (`/feedback`), and dataset contribution endpoints
(`/contribute/*`).

Inference runs inside a threadpool via `asyncio.to_thread` so CPU PyTorch calls never
block the FastAPI event loop or `/health`. The pipeline singleton is constructed once
during startup lifespan.
"""

import asyncio
import json
import os
import time
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from aeroid_app import ask, contribute, feedback, gallery, play, taxonomy
from aeroid_app.log import log_event
from aeroid_app.model import (
    family_confidence_threshold,
    get_predictor,
    high_confidence_threshold,
    low_confidence_threshold,
)
from aeroid_app.pipeline import (
    CatalogEntry,
    CatalogResponse,
    CropBox,
    FeedbackRequest,
    FeedbackResponse,
    HealthResponse,
    PredictResponse,
    get_pipeline,
)

API_VERSION = "0.4.0"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
DEFAULT_CORS_ORIGINS = (
    "http://localhost:3000,"
    "http://127.0.0.1:3000,"
    "http://localhost:5173,"
    "http://127.0.0.1:5173"
)


def cors_origins() -> list[str]:
    raw = os.environ.get("AEROID_CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Build the pipeline singleton (loading ViT weights & any configured stages) at startup."""
    del app
    start = time.perf_counter()
    pipeline = get_pipeline()
    log_event(
        "model_loaded",
        model=pipeline.model_name,
        is_stub=pipeline.is_stub,
        load_ms=round((time.perf_counter() - start) * 1000),
    )
    yield


app = FastAPI(
    title="AeroID API",
    description="Tool-augmented aircraft identification backend API.",
    version=API_VERSION,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(ask.router)
app.include_router(contribute.router)
app.include_router(gallery.router)
app.include_router(play.router)


def _parse_crop_box(
    crop_x: float | None,
    crop_y: float | None,
    crop_w: float | None,
    crop_h: float | None,
) -> CropBox | None:
    vals = (crop_x, crop_y, crop_w, crop_h)
    if all(v is None for v in vals):
        return None
    if any(v is None for v in vals):
        raise HTTPException(422, "Provide all four crop coordinates (crop_x, crop_y, crop_w, crop_h).")
    try:
        return CropBox(x=crop_x, y=crop_y, width=crop_w, height=crop_h)
    except ValueError as error:
        raise HTTPException(422, f"Invalid crop coordinates: {error}") from error


def run_pipeline(
    image_bytes: bytes,
    filename: str,
    *,
    top_k: int = 5,
    crop_box: CropBox | None = None,
    registration: str | None = None,
    on_stage: Callable[[str, object], None] | None = None,
) -> PredictResponse:
    """Execute the cached AeroID inference pipeline."""
    pipeline = get_pipeline()
    try:
        return pipeline.run(
            image_bytes,
            filename,
            top_k=top_k,
            crop_box=crop_box,
            registration=registration,
            on_stage=on_stage,
        )
    except (OSError, ValueError) as error:
        raise HTTPException(400, "Could not read the image.") from error


# ---------- Routes ----------
@app.get("/")
def root() -> dict:
    return {
        "service": "aeroid-api",
        "version": API_VERSION,
        "docs": "/docs",
        "health": "/health",
        "catalog": "/catalog",
    }


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    pipeline = get_pipeline()
    return HealthResponse(
        status="ok",
        model=pipeline.model_name,
        is_stub=pipeline.is_stub,
        img_size=pipeline.img_size,
        num_classes=pipeline.num_classes,
        low_confidence_threshold=low_confidence_threshold(),
        family_confidence_threshold=family_confidence_threshold(),
        high_confidence_threshold=high_confidence_threshold(),
        stages=pipeline.stage_statuses(),
        llm_model=pipeline.llm_model,
    )


@app.get("/catalog", response_model=CatalogResponse)
def catalog() -> CatalogResponse:
    predictor = get_predictor()
    raw_classes = taxonomy.load_classes()
    if predictor is not None:
        supported_variants = set(predictor.classes)
        model_name = predictor.run_name
    else:
        supported_variants = {
            row["variant"] for row in raw_classes if row["fgvc_variant"] == row["variant"]
        }
        model_name = "stub"

    entries = [
        CatalogEntry(
            variant=row["variant"],
            label=row["label"],
            family=row["family"],
            manufacturer=row["manufacturer"],
            fgvc_variant=row["fgvc_variant"],
            in_model=row["variant"] in supported_variants,
            aliases=row["aliases"],
        )
        for row in raw_classes
    ]
    supported_count = sum(1 for entry in entries if entry.in_model)
    manufacturers = sorted({entry.manufacturer for entry in entries})
    return CatalogResponse(
        model=model_name,
        total_classes=len(entries),
        supported_count=supported_count,
        upcoming_count=len(entries) - supported_count,
        manufacturers=manufacturers,
        classes=entries,
    )


@app.post("/predict", response_model=PredictResponse)
async def predict(
    file: UploadFile = File(...),
    top_k: int = Query(default=5, ge=1, le=10),
    crop_x: float | None = Form(default=None),
    crop_y: float | None = Form(default=None),
    crop_w: float | None = Form(default=None),
    crop_h: float | None = Form(default=None),
    registration: str | None = Form(default=None),
) -> PredictResponse:
    start = time.perf_counter()
    try:
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(415, "Please upload a JPEG, PNG or WebP image.")
        crop_box = _parse_crop_box(crop_x, crop_y, crop_w, crop_h)
        data = await file.read()
        if not data:
            raise HTTPException(400, "The uploaded file is empty.")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Image is larger than 10 MB.")
        result = await asyncio.to_thread(
            run_pipeline,
            data,
            file.filename or "upload",
            top_k=top_k,
            crop_box=crop_box,
            registration=registration,
        )
    except HTTPException as error:
        log_event(
            "predict_rejected",
            severity="WARNING",
            status=error.status_code,
            reason=error.detail,
            content_type=file.content_type,
        )
        raise
    except Exception as error:
        log_event("predict_failed", severity="ERROR", error=repr(error))
        raise

    log_event(
        "prediction",
        request_id=result.request_id,
        latency_ms=round((time.perf_counter() - start) * 1000),
        is_stub=result.is_stub,
        crop_applied=result.crop_applied,
        answer_kind=result.final.answer_kind,
        decided_by=result.final.decided_by,
        variant=result.vit.variant,
        confidence=result.vit.confidence,
        family_confidence=result.vit.family_confidence,
        is_low_confidence=result.vit.is_low_confidence,
        image_bytes=len(data),
    )
    return result


@app.post("/predict/stream")
async def predict_stream(
    file: UploadFile = File(...),
    top_k: int = Query(default=5, ge=1, le=10),
) -> StreamingResponse:
    """The same identification as /predict, sent piece by piece as each stage finishes.

    The reply is a stream of lines, each one JSON object (NDJSON):

        {"stage": "vit", "data": {...}}        the classifier's result
        {"stage": "ocr", "data": {...}}        the registration reading
        {"stage": "registry", "data": {...}}   the registry lookup
        {"stage": "final", "data": {...}}      the complete response, exactly as /predict returns it
        {"stage": "error", "status": 400, "detail": "..."}   instead of "final" if it failed

    The page uses it to show each step as it completes instead of one long wait. A bad
    upload is still rejected with a normal error status before any stream starts.
    """
    start = time.perf_counter()
    try:
        if file.content_type not in ALLOWED_TYPES:
            raise HTTPException(415, "Please upload a JPEG, PNG or WebP image.")
        data = await file.read()
        if not data:
            raise HTTPException(400, "The uploaded file is empty.")
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Image is larger than 10 MB.")
    except HTTPException as error:
        log_event("predict_rejected", severity="WARNING", status=error.status_code,
                  reason=error.detail, content_type=file.content_type)
        raise

    filename = file.filename or "upload"
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    def on_stage(name: str, result: object) -> None:
        # Called from the worker thread as each stage finishes; hand the line to the event loop.
        loop.call_soon_threadsafe(queue.put_nowait, {"stage": name, "data": result.model_dump(mode="json")})

    async def work() -> None:
        try:
            result = await asyncio.to_thread(run_pipeline, data, filename, top_k=top_k, on_stage=on_stage)
            log_event(
                "prediction",
                request_id=result.request_id,
                latency_ms=round((time.perf_counter() - start) * 1000),
                is_stub=result.is_stub,
                crop_applied=False,
                answer_kind=result.final.answer_kind,
                decided_by=result.final.decided_by,
                variant=result.vit.variant,
                confidence=result.vit.confidence,
                family_confidence=result.vit.family_confidence,
                is_low_confidence=result.vit.is_low_confidence,
                image_bytes=len(data),
                streamed=True,
            )
            await queue.put({"stage": "final", "data": result.model_dump(mode="json")})
        except HTTPException as error:
            log_event("predict_rejected", severity="WARNING", status=error.status_code, reason=error.detail)
            await queue.put({"stage": "error", "status": error.status_code, "detail": error.detail})
        except Exception as error:  # noqa: BLE001 — report it on the stream, which is already open
            log_event("predict_failed", severity="ERROR", error=repr(error))
            await queue.put({"stage": "error", "status": 500, "detail": "Something went wrong. Please try again."})
        finally:
            await queue.put(None)

    task = asyncio.create_task(work())

    async def lines():
        while (item := await queue.get()) is not None:
            yield json.dumps(item) + "\n"
        await task

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        # Tell proxies (the frontend's Nginx) not to hold lines back until the end.
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


@app.post("/feedback", response_model=FeedbackResponse)
def submit_feedback(payload: FeedbackRequest) -> FeedbackResponse:
    record = {
        "request_id": payload.request_id,
        "verdict": payload.verdict,
        "predicted_type": feedback.clean_note(payload.predicted_type, 120),
        "correct_variant": feedback.clean_note(payload.correct_variant, 120),
        "note": feedback.clean_note(payload.note, 240),
    }
    feedback.append_feedback(record)
    log_event("prediction_feedback", **record)
    return FeedbackResponse(
        status="recorded",
        request_id=payload.request_id,
        verdict=payload.verdict,
    )
