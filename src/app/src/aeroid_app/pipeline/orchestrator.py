"""Pipeline orchestrator: singleton construction, ViT || OCR parallelism, fault isolation."""

import io
import os
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache

from aeroid_app import registration as reg_module
from aeroid_app.log import log_event
from aeroid_app.model import (
    VitPredictor,
    compute_model_view_box,
    family_confidence_threshold,
    get_predictor,
    high_confidence_threshold,
    low_confidence_threshold,
)
from aeroid_app.pipeline.schemas import (
    CropBox,
    FinalResult,
    HealthStages,
    OcrResult,
    PipelineMeta,
    PredictResponse,
    RegistryResult,
    RouterResult,
    VitCandidate,
    VitResult,
)
from aeroid_app.pipeline.stages import (
    DemoRegistryStage,
    OcrStage,
    OpenSkyRegistryStage,
    PipelineContext,
    RapidOcrStage,
    RegistryStage,
    RouterStage,
    SynthesisStage,
    UnconfiguredOcrStage,
    UnconfiguredRegistryStage,
    UnconfiguredRouterStage,
    VisionStage,
    VitDirectSynthesisStage,
    VitVisionStage,
)


def stub_response(
    filename: str,
    *,
    request_id: str | None = None,
    top_k: int = 5,
    crop_applied: bool = False,
    model_view_box: CropBox | None = None,
) -> PredictResponse:
    """Placeholder response when no trained model weights are configured locally."""
    candidates = [
        VitCandidate(
            variant="737-800",
            family="Boeing 737",
            manufacturer="Boeing",
            label="Boeing 737-800",
            confidence=0.74,
        ),
        VitCandidate(
            variant="737-900",
            family="Boeing 737",
            manufacturer="Boeing",
            label="Boeing 737-900",
            confidence=0.14,
        ),
        VitCandidate(
            variant="737-700",
            family="Boeing 737",
            manufacturer="Boeing",
            label="Boeing 737-700",
            confidence=0.06,
        ),
        VitCandidate(
            variant="737-400",
            family="Boeing 737",
            manufacturer="Boeing",
            label="Boeing 737-400",
            confidence=0.03,
        ),
        VitCandidate(
            variant="A320",
            family="A320",
            manufacturer="Airbus",
            label="Airbus A320",
            confidence=0.02,
        ),
    ][: max(1, top_k)]
    top1 = candidates[0]
    return PredictResponse(
        schema_version=2,
        request_id=request_id or uuid.uuid4().hex[:12],
        filename=filename,
        is_stub=True,
        crop_applied=crop_applied,
        pipeline=PipelineMeta(
            model="stub",
            total_latency_ms=1,
            low_confidence_threshold=low_confidence_threshold(),
            family_confidence_threshold=family_confidence_threshold(),
            high_confidence_threshold=high_confidence_threshold(),
        ),
        vit=VitResult(
            status="stub",
            latency_ms=1,
            variant=top1.variant,
            family=top1.family,
            manufacturer=top1.manufacturer,
            label=top1.label,
            confidence=top1.confidence,
            family_confidence=0.97,
            confidence_tier="high",
            is_low_confidence=False,
            top_k=candidates,
            model_view_box=model_view_box or CropBox(x=0.17, y=0.06, width=0.66, height=0.88),
        ),
        ocr=OcrResult(
            status="stub",
            latency_ms=0,
            registration="N12345",
            recognised=True,
            raw_text="N12345",
            confidence=0.94,
            bbox=CropBox(x=0.62, y=0.48, width=0.14, height=0.07),
        ),
        registry=RegistryResult(
            status="stub",
            latency_ms=0,
            registration="N12345",
            aircraft_type="Boeing 737-800",
            mapped_variant="737-800",
            agreement="variant",
            matches_vit=True,
            vit_rank=1,
            operator="Sample Airlines",
            source="stub-registry",
        ),
        router=RouterResult(
            status="stub",
            latency_ms=0,
            decision="accept_registry",
            score=0.97,
            reason="Stub mode: ViT and registry agree.",
        ),
        final=FinalResult(
            status="stub",
            method="stub",
            decided_by="stub",
            answer_kind="variant",
            aircraft_type="Boeing 737-800",
            variant="737-800",
            family="Boeing 737",
            manufacturer="Boeing",
            confidence=0.74,
            confidence_label="high",
            is_uncertain=False,
            reasoning="Sample prediction shown because no local model weights are mounted.",
            latency_ms=0,
        ),
    )


class AeroIdPipeline:
    """Coordinates Vision, OCR (parallel), Registry, Router, and Synthesis stages."""

    def __init__(
        self,
        *,
        vision: VisionStage | None,
        ocr: OcrStage,
        registry: RegistryStage,
        router: RouterStage,
        synthesis: SynthesisStage,
        model_name: str,
        img_size: int | None,
        num_classes: int,
    ):
        self.vision = vision
        self.ocr = ocr
        self.registry = registry
        self.router = router
        self.synthesis = synthesis
        self.model_name = model_name
        self.img_size = img_size
        self.num_classes = num_classes
        self.is_stub = vision is None

    @property
    def llm_model(self) -> str | None:
        """The LLM that gives the final answer, or None when the rules decide alone."""
        return None if self.is_stub else getattr(self.synthesis, "model_name", None)

    def stage_statuses(self) -> HealthStages:
        if self.is_stub:
            return HealthStages(
                vit="stub",
                ocr="stub",
                registry="stub",
                router="stub",
                synthesis="stub",
            )
        assert self.vision is not None
        return HealthStages(
            vit=self.vision.stage_status,
            ocr=self.ocr.stage_status,
            registry=self.registry.stage_status,
            router=self.router.stage_status,
            synthesis=self.synthesis.stage_status,
        )

    def run(
        self,
        image_bytes: bytes,
        filename: str,
        *,
        top_k: int = 5,
        crop_box: CropBox | None = None,
        registration: str | None = None,
        request_id: str | None = None,
        on_stage: Callable[[str, object], None] | None = None,
    ) -> PredictResponse:
        """Run every stage and return the full response.

        `on_stage(name, result)` is called as soon as each of "vit", "ocr" and "registry"
        finishes, so a caller can show progress while the later stages are still running.
        """
        req_id = request_id or uuid.uuid4().hex[:12]

        def announce(name: str, result: object) -> None:
            if on_stage is not None:
                on_stage(name, result)

        if self.is_stub or self.vision is None:
            view_box: CropBox | None = None
            try:
                from PIL import Image

                with Image.open(io.BytesIO(image_bytes)) as img:
                    raw_box = compute_model_view_box(
                        img.size[0],
                        img.size[1],
                        384,
                        "crop",
                        (crop_box.x, crop_box.y, crop_box.width, crop_box.height) if crop_box else None,
                    )
                    view_box = CropBox(**raw_box)
            except Exception:  # noqa: BLE001 — stub mode never fails on view box calculation
                view_box = None
            return stub_response(
                filename,
                request_id=req_id,
                top_k=top_k,
                crop_applied=crop_box is not None,
                model_view_box=view_box,
            )

        cleaned_reg = registration.strip() if registration and registration.strip() else None
        normalized_user_reg: str | None = None
        if cleaned_reg is not None:
            norm, _recognised = reg_module.normalize(cleaned_reg)
            normalized_user_reg = norm or cleaned_reg.upper()

        ctx = PipelineContext(
            request_id=req_id,
            image_bytes=image_bytes,
            filename=filename,
            crop_box=crop_box,
            user_registration=normalized_user_reg,
            top_k=top_k,
        )
        total_start = time.perf_counter()

        # Run Vision and OCR concurrently whenever OCR is configured.
        # User-entered registrations stay in `ctx.user_registration` so OCR is never faked.
        if self.ocr.stage_status != "not_configured":
            with ThreadPoolExecutor(max_workers=2) as pool:
                running = {pool.submit(self.vision.run, ctx): "vit", pool.submit(self._run_ocr, ctx): "ocr"}
                for future in as_completed(running):   # whichever finishes first is announced first
                    name = running[future]
                    setattr(ctx, name, future.result())
                    announce(name, getattr(ctx, name))
        else:
            ctx.vit = self.vision.run(ctx)
            announce("vit", ctx.vit)
            ctx.ocr = self._run_ocr(ctx)
            announce("ocr", ctx.ocr)

        ctx.registry = self._run_registry(ctx)
        announce("registry", ctx.registry)
        ctx.router = self._run_router(ctx)
        final = self._run_synthesis(ctx)
        total_ms = round((time.perf_counter() - total_start) * 1000)

        return PredictResponse(
            schema_version=2,
            request_id=req_id,
            filename=filename,
            is_stub=False,
            crop_applied=crop_box is not None,
            user_registration=normalized_user_reg,
            pipeline=PipelineMeta(
                model=self.model_name,
                total_latency_ms=total_ms,
                low_confidence_threshold=low_confidence_threshold(),
                family_confidence_threshold=family_confidence_threshold(),
                high_confidence_threshold=high_confidence_threshold(),
            ),
            vit=ctx.vit,
            ocr=ctx.ocr,
            registry=ctx.registry,
            router=ctx.router,
            final=final,
        )

    def _run_ocr(self, ctx: PipelineContext) -> OcrResult:
        start = time.perf_counter()
        try:
            return self.ocr.run(ctx)
        except Exception as error:  # noqa: BLE001 — isolate non-vision stage failures
            log_event("stage_failed", severity="WARNING", stage="ocr", request_id=ctx.request_id, error=repr(error))
            return OcrResult(
                status="error",
                latency_ms=round((time.perf_counter() - start) * 1000),
                detail="OCR stage encountered an error and was skipped.",
            )

    def _run_registry(self, ctx: PipelineContext) -> RegistryResult:
        if self.registry.stage_status == "not_configured":
            return self.registry.run(ctx)
        # Skip registry lookup cleanly when neither user nor OCR provided a registration.
        effective_reg = ctx.user_registration or (ctx.ocr.registration if ctx.ocr else None)
        if not effective_reg:
            return RegistryResult(
                status="skipped",
                latency_ms=0,
                is_demo=self.registry.stage_status == "stub",
                detail="Skipped because no registration was provided.",
            )
        start = time.perf_counter()
        try:
            return self.registry.run(ctx)
        except Exception as error:  # noqa: BLE001 — isolate non-vision stage failures
            log_event(
                "stage_failed",
                severity="WARNING",
                stage="registry",
                request_id=ctx.request_id,
                error=repr(error),
            )
            return RegistryResult(
                status="error",
                latency_ms=round((time.perf_counter() - start) * 1000),
                detail="Registry stage encountered an error and was skipped.",
            )

    def _run_router(self, ctx: PipelineContext) -> RouterResult:
        start = time.perf_counter()
        try:
            return self.router.run(ctx)
        except Exception as error:  # noqa: BLE001 — isolate router failures
            log_event("stage_failed", severity="WARNING", stage="router", request_id=ctx.request_id, error=repr(error))
            return RouterResult(
                status="error",
                latency_ms=round((time.perf_counter() - start) * 1000),
                reason="Router stage encountered an error.",
            )

    def _run_synthesis(self, ctx: PipelineContext) -> FinalResult:
        try:
            return self.synthesis.run(ctx)
        except Exception as error:  # noqa: BLE001 — isolate synthesis failures to ViT fallback
            log_event(
                "stage_failed",
                severity="WARNING",
                stage="synthesis",
                request_id=ctx.request_id,
                error=repr(error),
            )
            fallback = VitDirectSynthesisStage().run(ctx)
            return fallback.model_copy(
                update={"reasoning": f"{fallback.reasoning} (Synthesis fell back to visual classifier.)"}
            )


def build_pipeline(
    predictor: VitPredictor | None,
    *,
    ocr: OcrStage | None = None,
    registry: RegistryStage | None = None,
    router: RouterStage | None = None,
    synthesis: SynthesisStage | None = None,
) -> AeroIdPipeline:
    """Construct a pipeline from stage implementations (used by lifespan & unit tests)."""
    return AeroIdPipeline(
        vision=VitVisionStage(predictor) if predictor is not None else None,
        ocr=ocr or UnconfiguredOcrStage(),
        registry=registry or UnconfiguredRegistryStage(),
        router=router or UnconfiguredRouterStage(),
        synthesis=synthesis or VitDirectSynthesisStage(),
        model_name=predictor.run_name if predictor is not None else "stub",
        img_size=predictor.img_size if predictor is not None else None,
        num_classes=len(predictor.classes) if predictor is not None else 100,
    )


@lru_cache(maxsize=1)
def get_pipeline() -> AeroIdPipeline:
    """Build and cache the pipeline singleton once at startup (lifespan).

    Future OCR, Registry, Router, and LLM implementations read their env vars here
    (AEROID_OCR_PROVIDER, AEROID_REGISTRY_PROVIDER, AEROID_LLM_PROVIDER) and fall
    back gracefully to `not_configured` when unset or missing credentials.
    """
    predictor = get_predictor()
    model_classes = set(predictor.classes) if predictor is not None else None

    # Registry: "opensky" is the bundled snapshot table; "demo" is the 7 sample records.
    registry_stage: RegistryStage | None = None
    reg_provider = os.environ.get("AEROID_REGISTRY_PROVIDER", "").strip().lower()
    if reg_provider == "opensky":
        registry_stage = OpenSkyRegistryStage(model_classes=model_classes)
    elif reg_provider in {"demo", "local_cache"}:
        registry_stage = DemoRegistryStage(model_classes=model_classes)
    elif reg_provider:
        log_event(
            "stage_provider_unimplemented",
            severity="WARNING",
            env="AEROID_REGISTRY_PROVIDER",
            value=reg_provider,
        )

    # OCR: "rapidocr" reads the registration off the photo. If the engine cannot be
    # loaded the stage stays "not_configured" and the app keeps working on the photo alone.
    ocr_stage: OcrStage | None = None
    ocr_provider = os.environ.get("AEROID_OCR_PROVIDER", "").strip().lower()
    if ocr_provider == "rapidocr" and predictor is not None:
        try:
            ocr_stage = RapidOcrStage()
        except Exception as error:  # noqa: BLE001 — a missing OCR engine must not stop the app
            log_event("stage_load_failed", severity="ERROR", stage="ocr", error=repr(error))
    elif ocr_provider and ocr_provider != "rapidocr":
        log_event(
            "stage_provider_unimplemented",
            severity="WARNING",
            env="AEROID_OCR_PROVIDER",
            value=ocr_provider,
        )

    # LLM: "gemini" lets a cheap Gemini model on Vertex AI give the final answer from the
    # photo and the tools' evidence. Without credentials (a laptop, a grader's machine) it
    # cannot be created; the rule-based answer is then used, exactly as with no LLM set.
    synthesis_stage: SynthesisStage | None = None
    llm_provider = os.environ.get("AEROID_LLM_PROVIDER", "").strip().lower()
    if llm_provider == "gemini" and predictor is not None:
        try:
            from aeroid_app import llm
            from aeroid_app.pipeline.llm_synthesis import LlmSynthesisStage

            synthesis_stage = LlmSynthesisStage(
                llm.GeminiJudge(
                    model=os.environ.get("AEROID_LLM_MODEL", "").strip() or llm.DEFAULT_MODEL,
                    location=os.environ.get("AEROID_LLM_LOCATION", "").strip() or llm.DEFAULT_LOCATION,
                ),
                daily_limit=int(os.environ.get("AEROID_LLM_DAILY_LIMIT", "500")),
            )
        except Exception as error:  # noqa: BLE001 — a missing LLM must not stop the app
            log_event("stage_load_failed", severity="ERROR", stage="llm", error=repr(error))
    elif llm_provider and llm_provider != "gemini":
        log_event(
            "stage_provider_unimplemented",
            severity="WARNING",
            env="AEROID_LLM_PROVIDER",
            value=llm_provider,
        )
    return build_pipeline(predictor, ocr=ocr_stage, registry=registry_stage, synthesis=synthesis_stage)
