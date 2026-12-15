"""Stage protocols, shared PipelineContext, and default Milestone 4 implementations.

Every stage receives one `PipelineContext` containing the original image bytes (untouched
for OCR), optional normalized crop coordinates (applied only for ViT), a `request_id`,
an optional deadline, and upstream stage outputs.

To connect OCR, Registry, Router, or LLM synthesis later, implement the matching Protocol
below and wire it in `get_pipeline()` / `build_pipeline()` in `orchestrator.py`.
"""

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from aeroid_app import ocr as ocr_rules
from aeroid_app import registration_types, taxonomy
from aeroid_app.model import (
    VitPredictor,
    family_confidence_threshold,
    high_confidence_threshold,
    low_confidence_threshold,
)
from aeroid_app.pipeline.schemas import (
    AgreementKind,
    AttentionMap,
    CropBox,
    FinalResult,
    OcrCandidate,
    OcrResult,
    RegistryResult,
    RouterResult,
    StageStatus,
    StepSources,
    VitCandidate,
    VitResult,
)


@dataclass
class PipelineContext:
    """Mutable per-request state passed across all pipeline stages."""

    request_id: str
    image_bytes: bytes
    filename: str
    crop_box: CropBox | None = None
    user_registration: str | None = None
    top_k: int = 5
    deadline_monotonic: float | None = None
    vit: VitResult | None = None
    ocr: OcrResult | None = None
    registry: RegistryResult | None = None
    router: RouterResult | None = None


class VisionStage(Protocol):
    stage_status: StageStatus

    def run(self, ctx: PipelineContext) -> VitResult: ...


class OcrStage(Protocol):
    stage_status: StageStatus

    def run(self, ctx: PipelineContext) -> OcrResult: ...


class RegistryStage(Protocol):
    stage_status: StageStatus

    def run(self, ctx: PipelineContext) -> RegistryResult: ...


class RouterStage(Protocol):
    stage_status: StageStatus

    def run(self, ctx: PipelineContext) -> RouterResult: ...


class SynthesisStage(Protocol):
    stage_status: StageStatus

    def run(self, ctx: PipelineContext) -> FinalResult: ...


def compute_registry_agreement(
    raw_aircraft_type: str,
    vit: VitResult,
    model_classes: set[str] | None = None,
) -> tuple[str | None, AgreementKind, int | None]:
    """Map a registry aircraft string to AeroID taxonomy and compare against ViT output.

    Returns (mapped_variant, agreement, vit_rank).
    """
    entry = taxonomy.resolve_aircraft_type(raw_aircraft_type)
    if entry is None:
        return None, "none", None

    mapped_variant = entry["variant"]
    fgvc_variant = entry.get("fgvc_variant")
    comparable = fgvc_variant or mapped_variant

    if model_classes is not None and comparable not in model_classes:
        return mapped_variant, "not_in_model", None

    vit_rank = next(
        (
            idx
            for idx, cand in enumerate(vit.top_k, start=1)
            if cand.variant in {mapped_variant, comparable}
        ),
        None,
    )

    if vit.variant in {mapped_variant, comparable}:
        return mapped_variant, "variant", vit_rank or 1
    if vit.family != "unknown" and entry["family"] == vit.family:
        return mapped_variant, "family", vit_rank
    return mapped_variant, "none", vit_rank


class VitVisionStage:
    """Runs the trained Vision Transformer and returns top-K + family probability rollup."""

    stage_status: StageStatus = "ok"

    def __init__(self, predictor: VitPredictor):
        self.predictor = predictor

    def run(self, ctx: PipelineContext) -> VitResult:
        start = time.perf_counter()
        box = (
            (ctx.crop_box.x, ctx.crop_box.y, ctx.crop_box.width, ctx.crop_box.height)
            if ctx.crop_box is not None
            else None
        )
        raw = self.predictor.predict(ctx.image_bytes, top_k=ctx.top_k, crop_box=box)
        latency_ms = round((time.perf_counter() - start) * 1000)
        view_box = raw.get("model_view_box")
        attn_map = raw.get("attention_map")
        return VitResult(
            status="ok",
            latency_ms=latency_ms,
            variant=raw["variant"],
            family=raw["family"],
            manufacturer=raw["manufacturer"],
            label=raw["label"],
            confidence=raw["confidence"],
            family_confidence=raw["family_confidence"],
            confidence_tier=raw["confidence_tier"],
            is_low_confidence=raw["is_low_confidence"],
            top_k=[VitCandidate(**candidate) for candidate in raw["top_k"]],
            model_view_box=CropBox(**view_box) if view_box else None,
            attention_map=AttentionMap(**attn_map) if attn_map else None,
        )


class UnconfiguredOcrStage:
    stage_status: StageStatus = "not_configured"

    def run(self, ctx: PipelineContext) -> OcrResult:
        del ctx
        return OcrResult(status="not_configured", latency_ms=0)


class RapidOcrStage:
    """Reads the registration off the photo with RapidOCR (see aeroid_app/ocr.py).

    Runs on the original, uncropped photo. `reader` is anything with a
    `read(image_bytes) -> list[OcrText]` method, so tests can pass a fake.
    """

    stage_status: StageStatus = "ok"

    def __init__(self, reader=None):
        self.reader = reader or ocr_rules.RapidOcrReader()

    @staticmethod
    def _box(item: ocr_rules.OcrText) -> CropBox | None:
        if item.box is None:
            return None
        x, y, width, height = item.box
        try:
            return CropBox(x=x, y=y, width=width, height=height)
        except ValueError:
            return None

    def run(self, ctx: PipelineContext) -> OcrResult:
        start = time.perf_counter()
        texts = self.reader.read(ctx.image_bytes)
        pick = ocr_rules.pick_registration(texts)
        latency_ms = round((time.perf_counter() - start) * 1000)
        candidates = [
            OcrCandidate(text=item.text, confidence=min(max(item.score, 0.0), 1.0), bbox=self._box(item))
            for item in sorted(texts, key=lambda t: -t.score)[:12]
        ]
        if pick is None:
            return OcrResult(
                status="no_match",
                latency_ms=latency_ms,
                candidates=candidates,
                detail="No registration could be read from this photo.",
            )
        how = {
            "registry": "Read from the photo and found in the registry.",
            "pattern": "Read from the photo; it has the form of a registration.",
            "near": (
                f'Read as "{pick.source.text}"; corrected to the one known aircraft '
                "that differs by a single character."
            ),
        }[pick.how]
        return OcrResult(
            status="ok",
            latency_ms=latency_ms,
            registration=pick.registration,
            recognised=True,
            raw_text=pick.source.text,
            confidence=min(max(pick.source.score, 0.0), 1.0),
            bbox=self._box(pick.source),
            candidates=candidates,
            detail=how,
        )


class UnconfiguredRegistryStage:
    stage_status: StageStatus = "not_configured"

    def run(self, ctx: PipelineContext) -> RegistryResult:
        del ctx
        return RegistryResult(status="not_configured", latency_ms=0)


SAMPLE_REGISTRY_FILE = Path(__file__).resolve().parent.parent / "sample_registry.json"


class DemoRegistryStage:
    """Demo airframe lookup backed by 7 hand-curated sample records (`sample_registry.json`).

    Reports `stage_status = "stub"` in `/health` and `is_demo = True` on every response so
    callers and the UI always disclose that this is demo data rather than a live FAA/OpenSky
    database. Replaced by live registry lookup in Milestone 5.
    """

    stage_status: StageStatus = "stub"

    def __init__(
        self,
        *,
        model_classes: set[str] | None = None,
        records: dict[str, dict] | None = None,
    ):
        self.model_classes = model_classes
        if records is not None:
            self.records = records
        elif SAMPLE_REGISTRY_FILE.is_file():
            self.records = json.loads(SAMPLE_REGISTRY_FILE.read_text(encoding="utf-8"))
        else:
            self.records = {}

    def run(self, ctx: PipelineContext) -> RegistryResult:
        start = time.perf_counter()
        reg = ctx.user_registration or (ctx.ocr.registration if ctx.ocr else None)
        if not reg:
            return RegistryResult(
                status="skipped",
                latency_ms=0,
                is_demo=True,
                detail="Skipped because no registration was provided.",
            )
        hit = self.records.get(reg)
        elapsed = round((time.perf_counter() - start) * 1000)
        if not hit:
            return RegistryResult(
                status="no_match",
                latency_ms=elapsed,
                is_demo=True,
                registration=reg,
                source="demo_sample_records",
                detail=(
                    f"{reg} is not in the 7 bundled demo records. "
                    "Live OpenSky/FAA registry lookup is planned for Milestone 5."
                ),
            )
        raw_type = hit["aircraft_type"]
        mapped, agreement, vit_rank = (
            compute_registry_agreement(raw_type, ctx.vit, self.model_classes)
            if ctx.vit is not None
            else (None, "none", None)
        )
        return RegistryResult(
            status="stub",
            latency_ms=elapsed,
            is_demo=True,
            registration=reg,
            aircraft_type=raw_type,
            mapped_variant=mapped,
            agreement=agreement,
            matches_vit=agreement == "variant",
            vit_rank=vit_rank,
            operator=hit.get("operator"),
            record_date=None,
            source="demo_sample_records",
        )


class OpenSkyRegistryStage:
    """Looks a registration up in the bundled registry table (registration_types.json,
    a snapshot built from the OpenSky Network aircraft database).

    The table only knows aircraft of the types AeroID handles, and it is a snapshot, so
    "not found" is a normal outcome and the pipeline then relies on the photo alone.
    """

    stage_status: StageStatus = "ok"
    SOURCE = "opensky_snapshot"
    SOURCE_URL = "https://opensky-network.org"

    def __init__(self, *, model_classes: set[str] | None = None):
        self.model_classes = model_classes

    def run(self, ctx: PipelineContext) -> RegistryResult:
        start = time.perf_counter()
        reg = ctx.user_registration or (ctx.ocr.registration if ctx.ocr else None)
        if not reg:
            return RegistryResult(status="skipped", latency_ms=0,
                                  detail="Skipped because no registration was read.")
        types = registration_types.lookup(reg)
        if not types:
            return RegistryResult(
                status="no_match",
                latency_ms=round((time.perf_counter() - start) * 1000),
                registration=reg,
                source=self.SOURCE,
                source_url=self.SOURCE_URL,
                detail=f"{reg} is not in the registry snapshot.",
            )
        # The table sometimes lists several types for one registration: close variants it
        # cannot tell apart (777-200 or 777-200ER), or conflicting records (B-30E3 appears as
        # both a 737 MAX 8 and an A321neo). The photo then chooses between them: first by
        # variant, then by family. All of them are named in `detail`, which the LLM also sees.
        chosen = types[0]
        if len(types) > 1 and ctx.vit is not None:
            variants = [c.variant for c in ctx.vit.top_k]
            families = [c.family for c in ctx.vit.top_k]
            in_photo = [t for t in types if t in variants]
            if in_photo:
                chosen = min(in_photo, key=variants.index)
            else:
                family_of = {t: (taxonomy.resolve_aircraft_type(t) or {}).get("family") for t in types}
                same_family = [t for t in types if family_of[t] in families]
                if same_family:
                    chosen = min(same_family, key=lambda t: families.index(family_of[t]))
        mapped, agreement, vit_rank = (
            compute_registry_agreement(chosen, ctx.vit, self.model_classes)
            if ctx.vit is not None
            else (None, "none", None)
        )
        return RegistryResult(
            status="ok",
            latency_ms=round((time.perf_counter() - start) * 1000),
            registration=reg,
            aircraft_type=chosen,
            mapped_variant=mapped,
            agreement=agreement,
            matches_vit=agreement == "variant",
            vit_rank=vit_rank,
            source=self.SOURCE,
            source_url=self.SOURCE_URL,
            detail=(f"The registry lists this airframe as one of: {', '.join(types)}."
                    if len(types) > 1 else None),
        )


class UnconfiguredRouterStage:
    stage_status: StageStatus = "not_configured"

    def run(self, ctx: PipelineContext) -> RouterResult:
        del ctx
        return RouterResult(status="not_configured", latency_ms=0)


def _sibling_phrase(vit: VitResult) -> str:
    """List up to 2 close sibling variants in the same family for family-level answers."""
    siblings = [
        c.variant
        for c in vit.top_k[1:]
        if c.family == vit.family and c.confidence >= 0.03
    ][:2]
    if not siblings:
        return f"Closest visual match is {vit.variant}."
    joined = " or ".join(siblings)
    return f"Closest visual match is {vit.variant}; could also be {joined}."


class VitDirectSynthesisStage:
    """Deterministic synthesiser producing self-contained `FinalResult` answers.

    Produces three natural answer shapes when running ViT-only:
      1. `variant`   — high confidence in a specific variant (>= high_threshold)
      2. `family`    — uncertain between sibling variants, confident on family (>= family_threshold)
      3. `uncertain` — neither variant nor family clears threshold

    Also produces fully consistent `final` metadata if OCR + Registry are plugged in
    ahead of an LLM stage (corroborating or overriding ViT without contradicting the hero card).
    """

    stage_status: StageStatus = "ok"

    def run(self, ctx: PipelineContext) -> FinalResult:
        assert ctx.vit is not None
        start = time.perf_counter()
        vit = ctx.vit
        ocr = ctx.ocr or OcrResult(status="not_configured")
        registry = ctx.registry or RegistryResult(status="not_configured")

        # Case 1: Registry (live or demo) returned an airframe match — reconcile against ViT.
        if registry.status in {"ok", "stub"} and registry.aircraft_type:
            resolved = taxonomy.resolve_aircraft_type(registry.aircraft_type)
            reg_label = resolved["label"] if resolved else registry.aircraft_type
            reg_variant = resolved["variant"] if resolved else registry.mapped_variant
            reg_family = resolved["family"] if resolved else None
            reg_mfr = resolved["manufacturer"] if resolved else None
            reg_num = ctx.user_registration or ocr.registration or registry.registration or "registration"
            source_noun = "Demo record" if registry.is_demo else "Registry record"

            # 1a. The photo and the registration point to different families.
            # If the photo has no real opinion (its best guess is below the low-confidence
            # threshold), the registry record is the better evidence and is used. A photo
            # that does have an opinion and disagrees is reported as a conflict: that is how
            # a misread or mistyped registration shows up.
            photo_is_unsure = vit.confidence < low_confidence_threshold()
            if registry.agreement == "none" and photo_is_unsure:
                return FinalResult(
                    status="ok",
                    method="registry_override",
                    decided_by="registry",
                    answer_kind="variant",
                    aircraft_type=reg_label,
                    variant=reg_variant,
                    family=reg_family,
                    manufacturer=reg_mfr,
                    confidence=None,
                    confidence_label="medium",
                    is_uncertain=False,
                    has_conflict=False,
                    step_sources=StepSources(manufacturer="registry", family="registry", variant="registry"),
                    reasoning=(
                        f"{source_noun} for {reg_num} lists {reg_label}. "
                        "The photo alone was not clear enough to confirm it."
                    ),
                    latency_ms=round((time.perf_counter() - start) * 1000),
                )
            if registry.agreement == "none":
                return FinalResult(
                    status="ok",
                    method="conflict",
                    decided_by="vit",
                    answer_kind="conflict",
                    aircraft_type="Photo and registration disagree",
                    variant=None,
                    family=None,
                    manufacturer=None,
                    confidence=None,
                    confidence_label="low",
                    is_uncertain=True,
                    has_conflict=True,
                    step_sources=StepSources(),
                    reasoning=(
                        f"{source_noun} for {reg_num} lists {reg_label}, but the photo looks "
                        f"closest to {vit.label}. Double-check the registration or reframe the photo."
                    ),
                    latency_ms=round((time.perf_counter() - start) * 1000),
                )

            # 1b. Corroborated (same variant or same family — photo & registration agree).
            if registry.agreement in {"variant", "family"} or registry.matches_vit is True:
                same_variant = registry.agreement == "variant" or registry.matches_vit is True
                steps = StepSources(
                    manufacturer="both",
                    family="both",
                    variant="both" if same_variant else "registry",
                )
                reason = (
                    f"Photo and {source_noun.lower()} for {reg_num} both match {reg_label}."
                    if same_variant
                    else (
                        f"Photo matches the {reg_family or vit.family} family; "
                        f"{source_noun.lower()} for {reg_num} narrows it to {reg_label}."
                    )
                )
                return FinalResult(
                    status="ok",
                    method="registry_verified",
                    decided_by="registry",
                    answer_kind="variant",
                    aircraft_type=reg_label,
                    variant=reg_variant or vit.variant,
                    family=reg_family or vit.family,
                    manufacturer=reg_mfr or vit.manufacturer,
                    confidence=None,
                    confidence_label="high" if same_variant else "medium",
                    is_uncertain=False,
                    has_conflict=False,
                    step_sources=steps,
                    reasoning=reason,
                    latency_ms=round((time.perf_counter() - start) * 1000),
                )

            # 1c. Outside visual model (e.g., Boeing 787-8 not in the 100 FGVC classes).
            return FinalResult(
                status="ok",
                method="registry_override",
                decided_by="registry",
                answer_kind="variant",
                aircraft_type=reg_label,
                variant=reg_variant,
                family=reg_family,
                manufacturer=reg_mfr,
                confidence=None,
                confidence_label="medium",
                is_uncertain=False,
                has_conflict=False,
                step_sources=StepSources(
                    manufacturer="registry",
                    family="registry",
                    variant="registry",
                ),
                reasoning=(
                    f"{source_noun} for {reg_num} lists {reg_label}, which is not in the "
                    f"visual model's 100 classes (closest visual match: {vit.label})."
                ),
                latency_ms=round((time.perf_counter() - start) * 1000),
            )

        # Case 2: ViT-only three-shape evidence decision.
        high_cut = high_confidence_threshold()
        family_cut = family_confidence_threshold()
        low_cut = low_confidence_threshold()

        if vit.confidence >= high_cut:
            return FinalResult(
                status="ok",
                method="vit_direct",
                decided_by="vit",
                answer_kind="variant",
                aircraft_type=vit.label,
                variant=vit.variant,
                family=vit.family if vit.family != "unknown" else None,
                manufacturer=vit.manufacturer if vit.manufacturer != "unknown" else None,
                confidence=vit.confidence,
                confidence_label="high" if vit.confidence >= 0.75 else "medium",
                is_uncertain=False,
                has_conflict=False,
                step_sources=StepSources(manufacturer="photo", family="photo", variant="photo"),
                reasoning=f"Strong visual match for {vit.label}.",
                latency_ms=round((time.perf_counter() - start) * 1000),
            )

        if vit.family != "unknown" and vit.family_confidence >= family_cut:
            fam_label = f"{taxonomy.family_display_name(vit.family, vit.manufacturer)} family"
            fam_conf_label = (
                "medium"
                if vit.family_confidence >= 0.70 and vit.confidence >= low_cut
                else "low"
            )
            return FinalResult(
                status="ok",
                method="vit_direct",
                decided_by="vit",
                answer_kind="family",
                aircraft_type=fam_label,
                variant=vit.variant,
                family=vit.family,
                manufacturer=vit.manufacturer if vit.manufacturer != "unknown" else None,
                confidence=vit.family_confidence,
                confidence_label=fam_conf_label,
                is_uncertain=False,
                has_conflict=False,
                step_sources=StepSources(manufacturer="photo", family="photo", variant=None),
                reasoning=_sibling_phrase(vit),
                latency_ms=round((time.perf_counter() - start) * 1000),
            )

        return FinalResult(
            status="ok",
            method="abstain",
            decided_by="vit",
            answer_kind="uncertain",
            aircraft_type="Could not identify this aircraft",
            variant=None,
            family=None,
            manufacturer=None,
            confidence=vit.confidence,
            confidence_label="low",
            is_uncertain=True,
            has_conflict=False,
            step_sources=StepSources(),
            reasoning=(
                "No strong match among the 100 aircraft types this model knows. "
                "The image may not show an aircraft, the aircraft may be small in the frame, "
                "or it may be a newer model such as a Boeing 787 or Airbus A350."
            ),
            latency_ms=round((time.perf_counter() - start) * 1000),
        )
