"""Unit tests for the pluggable AeroID pipeline stages, taxonomy subcodes, and fault isolation."""

from aeroid_app import taxonomy
from aeroid_app.model import compute_model_view_box
from aeroid_app.pipeline import (
    AeroIdPipeline,
    CropBox,
    DemoRegistryStage,
    FinalResult,
    OcrResult,
    PipelineContext,
    RegistryResult,
    RouterResult,
    UnconfiguredOcrStage,
    UnconfiguredRegistryStage,
    UnconfiguredRouterStage,
    VitCandidate,
    VitDirectSynthesisStage,
    VitResult,
    compute_registry_agreement,
)


class FakeVisionStage:
    stage_status = "ok"

    def __init__(
        self,
        *,
        variant: str = "737-800",
        family: str = "Boeing 737",
        manufacturer: str = "Boeing",
        confidence: float = 0.42,
        family_confidence: float = 0.78,
        is_low_confidence: bool = False,
    ):
        self.variant = variant
        self.family = family
        self.manufacturer = manufacturer
        self.confidence = confidence
        self.family_confidence = family_confidence
        self.is_low_confidence = is_low_confidence

    def run(self, ctx: PipelineContext) -> VitResult:
        del ctx
        label = taxonomy.display_name(self.variant, self.manufacturer)
        return VitResult(
            status="ok",
            latency_ms=12,
            variant=self.variant,
            family=self.family,
            manufacturer=self.manufacturer,
            label=label,
            confidence=self.confidence,
            family_confidence=self.family_confidence,
            confidence_tier="low" if self.is_low_confidence else "moderate",
            is_low_confidence=self.is_low_confidence,
            top_k=[
                VitCandidate(
                    variant=self.variant,
                    family=self.family,
                    manufacturer=self.manufacturer,
                    label=label,
                    confidence=self.confidence,
                ),
                VitCandidate(
                    variant="737-900" if self.family == "Boeing 737" else "A320",
                    family=self.family,
                    manufacturer=self.manufacturer,
                    label=taxonomy.display_name(
                        "737-900" if self.family == "Boeing 737" else "A320",
                        self.manufacturer,
                    ),
                    confidence=0.26,
                ),
                VitCandidate(
                    variant="737-700" if self.family == "Boeing 737" else "A319",
                    family=self.family,
                    manufacturer=self.manufacturer,
                    label=taxonomy.display_name(
                        "737-700" if self.family == "Boeing 737" else "A319",
                        self.manufacturer,
                    ),
                    confidence=0.10,
                ),
            ],
        )


class WorkingOcrStage:
    stage_status = "ok"

    def __init__(self, reg: str | None = "N8765Q"):
        self.reg = reg

    def run(self, ctx: PipelineContext) -> OcrResult:
        # Original full-resolution bytes must always reach OCR unchanged.
        assert ctx.image_bytes == b"original-pixels"
        if self.reg is None:
            return OcrResult(status="no_match", latency_ms=6)
        return OcrResult(
            status="ok",
            latency_ms=8,
            registration=self.reg,
            recognised=True,
            raw_text=self.reg,
            confidence=0.96,
            bbox=CropBox(x=0.6, y=0.45, width=0.15, height=0.08),
        )


class WorkingRegistryStage:
    stage_status = "ok"

    def __init__(self, aircraft_type: str, operator: str = "KLM"):
        self.aircraft_type = aircraft_type
        self.operator = operator

    def run(self, ctx: PipelineContext) -> RegistryResult:
        assert ctx.vit is not None and ctx.ocr is not None
        mapped, agreement, vit_rank = compute_registry_agreement(self.aircraft_type, ctx.vit)
        return RegistryResult(
            status="ok",
            latency_ms=15,
            registration=ctx.ocr.registration,
            aircraft_type=self.aircraft_type,
            mapped_variant=mapped,
            agreement=agreement,
            matches_vit=agreement == "variant",
            vit_rank=vit_rank,
            operator=self.operator,
            source="opensky",
        )


class FailingOcrStage:
    stage_status = "ok"

    def run(self, ctx: PipelineContext) -> OcrResult:
        del ctx
        raise RuntimeError("OCR service timed out")


class FailingRegistryStage:
    stage_status = "ok"

    def run(self, ctx: PipelineContext) -> RegistryResult:
        del ctx
        raise RuntimeError("Registry API 503")


class FailingSynthesisStage:
    stage_status = "ok"

    def run(self, ctx: PipelineContext) -> FinalResult:
        del ctx
        raise RuntimeError("LLM quota exceeded")


def test_backend_taxonomy_resolves_subcodes_and_aliases():
    assert taxonomy.resolve_aircraft_type("Airbus A320-214")["variant"] == "A320"
    assert taxonomy.resolve_aircraft_type("Boeing 737-8AS")["variant"] == "737-800"
    assert taxonomy.resolve_aircraft_type("A330-343")["variant"] == "A330-300"
    assert taxonomy.resolve_aircraft_type("B738")["variant"] == "737-800"
    assert taxonomy.resolve_aircraft_type("Boeing 787-9")["variant"] == "787-9"


def test_three_natural_vit_only_answer_shapes():
    # 1. Confident variant (>= 0.65)
    p_var = AeroIdPipeline(
        vision=FakeVisionStage(confidence=0.81, family_confidence=0.92),
        ocr=UnconfiguredOcrStage(),
        registry=UnconfiguredRegistryStage(),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    res_var = p_var.run(b"original-pixels", "shot.jpg")
    assert res_var.final.answer_kind == "variant"
    assert res_var.final.aircraft_type == "Boeing 737-800"
    assert res_var.final.confidence_label == "high"

    # 2. Confident family, unsure variant (< 0.65 variant, >= 0.50 family)
    p_fam = AeroIdPipeline(
        vision=FakeVisionStage(
            variant="A318",
            family="A320",
            manufacturer="Airbus",
            confidence=0.58,
            family_confidence=0.74,
        ),
        ocr=UnconfiguredOcrStage(),
        registry=UnconfiguredRegistryStage(),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    res_fam = p_fam.run(b"original-pixels", "a320.jpg")
    assert res_fam.final.answer_kind == "family"
    assert res_fam.final.aircraft_type == "Airbus A320 family"
    assert "A318" in res_fam.final.reasoning and "A320" in res_fam.final.reasoning

    # 3. Uncertain (< 0.50 family, < 0.65 variant)
    p_unc = AeroIdPipeline(
        vision=FakeVisionStage(confidence=0.08, family_confidence=0.14, is_low_confidence=True),
        ocr=UnconfiguredOcrStage(),
        registry=UnconfiguredRegistryStage(),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    res_unc = p_unc.run(b"original-pixels", "car.jpg")
    assert res_unc.final.answer_kind == "uncertain"
    assert res_unc.final.is_uncertain is True
    assert res_unc.final.variant is None


def test_registry_corroboration_and_override_keep_final_self_consistent():
    # Registry agrees via Boeing customer code (737-8AS -> 737-800)
    p_agree = AeroIdPipeline(
        vision=FakeVisionStage(confidence=0.52, family_confidence=0.80),
        ocr=WorkingOcrStage("PH-BXE"),
        registry=WorkingRegistryStage("Boeing 737-8AS"),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    r_agree = p_agree.run(b"original-pixels", "shot.jpg")
    assert r_agree.registry.mapped_variant == "737-800"
    assert r_agree.registry.agreement == "variant"
    assert r_agree.final.method == "registry_verified"
    assert r_agree.final.decided_by == "registry"
    assert r_agree.final.variant == "737-800"

    # Registry overrides ViT with a newer aircraft outside FGVC (787-9)
    class OutOfModelRegistryStage(WorkingRegistryStage):
        def run(self, ctx: PipelineContext) -> RegistryResult:
            res = super().run(ctx)
            return res.model_copy(update={"agreement": "not_in_model"})

    p_override = AeroIdPipeline(
        vision=FakeVisionStage(confidence=0.52, family_confidence=0.80),
        ocr=WorkingOcrStage("PH-BHA"),
        registry=OutOfModelRegistryStage("Boeing 787-9"),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    r_override = p_override.run(b"original-pixels", "shot.jpg")
    assert r_override.final.method == "registry_override"
    assert r_override.final.decided_by == "registry"
    assert r_override.final.confidence is None
    assert r_override.final.aircraft_type == "Boeing 787-9"
    assert r_override.final.variant == "787-9"
    assert r_override.final.family == "Boeing 787"
    assert r_override.final.manufacturer == "Boeing"
    assert r_override.final.step_sources.variant == "registry"

    # Registry agrees on variant: never fabricates 0.90 confidence
    assert r_agree.final.confidence is None
    assert r_agree.final.step_sources.variant == "both"


def test_registry_is_skipped_when_ocr_finds_no_registration():
    pipeline = AeroIdPipeline(
        vision=FakeVisionStage(confidence=0.72, family_confidence=0.90),
        ocr=WorkingOcrStage(reg=None),
        registry=WorkingRegistryStage("Boeing 737-800"),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    res = pipeline.run(b"original-pixels", "shot.jpg")
    assert res.ocr.status == "no_match"
    assert res.registry.status == "skipped"


def test_non_vision_stage_failures_degrade_gracefully():
    class FailingRouterStage:
        stage_status = "ok"

        def run(self, ctx: PipelineContext) -> RouterResult:
            del ctx
            raise RuntimeError("Router failed")

    pipeline = AeroIdPipeline(
        vision=FakeVisionStage(confidence=0.78, family_confidence=0.92),
        ocr=FailingOcrStage(),
        registry=FailingRegistryStage(),
        router=FailingRouterStage(),
        synthesis=FailingSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    result = pipeline.run(b"original-pixels", "shot.jpg")
    assert result.vit.status == "ok"
    assert result.ocr.status == "error"
    assert result.registry.status == "skipped"
    assert result.router.status == "error"
    assert result.final.aircraft_type == "Boeing 737-800"
    assert "fell back to visual classifier" in result.final.reasoning


def test_family_confidence_label_stays_low_when_top_variant_is_weak():
    # Reproduces KLM 737-800 side-on result (29% top-1, 57% family): must NOT say medium/moderate.
    p_weak = AeroIdPipeline(
        vision=FakeVisionStage(
            variant="737-900",
            family="Boeing 737",
            manufacturer="Boeing",
            confidence=0.29,
            family_confidence=0.57,
            is_low_confidence=True,
        ),
        ocr=UnconfiguredOcrStage(),
        registry=UnconfiguredRegistryStage(),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    res_weak = p_weak.run(b"original-pixels", "klm737.jpg")
    assert res_weak.final.answer_kind == "family"
    assert res_weak.final.confidence_label == "low"

    # Stronger family rollup (61% top-1, 74% family) earns medium.
    p_mid = AeroIdPipeline(
        vision=FakeVisionStage(
            variant="A318",
            family="A320",
            manufacturer="Airbus",
            confidence=0.61,
            family_confidence=0.74,
            is_low_confidence=False,
        ),
        ocr=UnconfiguredOcrStage(),
        registry=UnconfiguredRegistryStage(),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )
    res_mid = p_mid.run(b"original-pixels", "af320.jpg")
    assert res_mid.final.answer_kind == "family"
    assert res_mid.final.confidence_label == "medium"


def test_compute_model_view_box_tracks_center_crop_and_user_crop():
    # 960x722 landscape photo under eval_mode="crop" at 384 px keeps ~66% of width.
    box = compute_model_view_box(960, 722, 384, "crop")
    assert 0.64 <= box["width"] <= 0.68
    assert 0.85 <= box["height"] <= 0.90
    assert box["x"] > 0.15

    # Squash preserves the full frame.
    sq = compute_model_view_box(960, 722, 384, "squash")
    assert sq == {"x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0}

    # Composing a user crop stays inside the user box.
    cropped = compute_model_view_box(960, 722, 384, "crop", (0.1, 0.2, 0.8, 0.6))
    assert cropped["x"] >= 0.1
    assert cropped["y"] >= 0.2
    assert cropped["x"] + cropped["width"] <= 0.9 + 1e-4
    assert cropped["y"] + cropped["height"] <= 0.8 + 1e-4


def test_user_entered_registration_reconciles_override_conflict_and_no_match():
    pipeline = AeroIdPipeline(
        vision=FakeVisionStage(
            variant="777-200",
            family="Boeing 777",
            manufacturer="Boeing",
            confidence=0.45,
            family_confidence=0.49,
            is_low_confidence=False,
        ),
        ocr=UnconfiguredOcrStage(),
        registry=DemoRegistryStage(model_classes={"777-200", "A319", "A320", "A380"}),
        router=UnconfiguredRouterStage(),
        synthesis=VitDirectSynthesisStage(),
        model_name="vit-test",
        img_size=384,
        num_classes=100,
    )

    # 1. Without user registration, registry skips cleanly and ViT abstains (49% < 50%).
    res_no_reg = pipeline.run(b"original-pixels", "787.jpg")
    assert res_no_reg.registry.status == "skipped"
    assert res_no_reg.final.answer_kind == "uncertain"
    assert res_no_reg.final.aircraft_type == "Could not identify this aircraft"

    # 2. Entering PH-TFK (787-8, not in model) resolves via demo registry without faking OCR.
    res_reg = pipeline.run(b"original-pixels", "787.jpg", registration="ph tfk")
    assert res_reg.user_registration == "PH-TFK"
    assert res_reg.ocr.status == "not_configured"
    assert res_reg.ocr.confidence is None
    assert res_reg.registry.status == "stub"
    assert res_reg.registry.is_demo is True
    assert res_reg.registry.source == "demo_sample_records"
    assert res_reg.registry.agreement == "not_in_model"
    assert res_reg.final.decided_by == "registry"
    assert res_reg.final.confidence is None
    assert res_reg.final.aircraft_type == "Boeing 787-8"
    assert res_reg.final.step_sources.manufacturer == "registry"

    # 3. Conflict: entering G-EUPT (in-model Airbus A319) on a Boeing 777/787 widebody photo
    # must NOT blindly declare Airbus A319 — surfaces explicit conflict state instead.
    res_conflict = pipeline.run(b"original-pixels", "787.jpg", registration="G-EUPT")
    assert res_conflict.registry.agreement == "none"
    assert res_conflict.final.answer_kind == "conflict"
    assert res_conflict.final.method == "conflict"
    assert res_conflict.final.has_conflict is True
    assert res_conflict.final.is_uncertain is True
    assert res_conflict.final.aircraft_type == "Photo and registration disagree"
    assert res_conflict.final.variant is None
    assert "G-EUPT" in res_conflict.final.reasoning and "A319" in res_conflict.final.reasoning

    # 4. Unknown registration returns honest no_match without overwriting ViT.
    res_miss = pipeline.run(b"original-pixels", "787.jpg", registration="N999ZZ")
    assert res_miss.registry.status == "no_match"
    assert res_miss.final.decided_by == "vit"
