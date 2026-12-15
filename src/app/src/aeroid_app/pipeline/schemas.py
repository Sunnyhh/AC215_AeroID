"""Typed Pydantic v2 response contracts shared between the API and frontend.

Design rules:
  - Outcome (`status`) is separate from mechanism (`final.method`, `final.decided_by`).
  - `final` is self-contained (structured aircraft_type, variant, family, manufacturer,
    confidence, answer_kind, decided_by) so the UI answer view keys purely off `final`
    and never contradicts a registry or LLM override.
  - `schema_version` versions browser-persisted responses safely across upgrades.
"""

from typing import Literal

from pydantic import BaseModel, Field

StageStatus = Literal["ok", "no_match", "skipped", "not_configured", "stub", "error"]
ConfidenceTier = Literal["high", "moderate", "low"]
ConfidenceLabel = Literal["high", "medium", "low"]
AgreementKind = Literal["variant", "family", "none", "not_in_model"]
RouterDecision = Literal["accept_vit", "accept_registry", "escalate_llm", "abstain"]
AnswerKind = Literal["variant", "family", "uncertain", "conflict"]
SynthesisMethod = Literal[
    "vit_direct",
    "registry_verified",
    "registry_override",
    "conflict",
    "llm_synthesis",
    "abstain",
    "stub",
]
DecidedBy = Literal["vit", "registry", "llm", "stub"]
StepSource = Literal["photo", "registry", "both"]


class CropBox(BaseModel):
    """Normalized [0, 1] bounding box in source-image coordinates."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)


class AttentionMap(BaseModel):
    """Normalized 2D ViT attention rollout grid (values scaled 0..100, row-major)."""

    grid_size: int = Field(ge=2)
    values: list[int]


class VitCandidate(BaseModel):
    variant: str
    family: str
    manufacturer: str
    label: str
    confidence: float = Field(ge=0.0, le=1.0)


class VitResult(BaseModel):
    status: StageStatus
    latency_ms: int = Field(default=0, ge=0)
    variant: str
    family: str
    manufacturer: str
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    family_confidence: float = Field(ge=0.0, le=1.0)
    confidence_tier: ConfidenceTier
    is_low_confidence: bool
    top_k: list[VitCandidate] = Field(default_factory=list)
    model_view_box: CropBox | None = None
    attention_map: AttentionMap | None = None


class OcrCandidate(BaseModel):
    text: str
    normalized: str | None = None
    recognised: bool = False
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    bbox: CropBox | None = None


class OcrResult(BaseModel):
    status: StageStatus
    latency_ms: int = Field(default=0, ge=0)
    registration: str | None = None
    recognised: bool | None = None
    raw_text: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    bbox: CropBox | None = None
    candidates: list[OcrCandidate] = Field(default_factory=list)
    detail: str | None = None


class RegistryResult(BaseModel):
    status: StageStatus
    latency_ms: int = Field(default=0, ge=0)
    is_demo: bool = False
    registration: str | None = None
    aircraft_type: str | None = None
    mapped_variant: str | None = None
    agreement: AgreementKind | None = None
    matches_vit: bool | None = None
    vit_rank: int | None = Field(default=None, ge=1)
    operator: str | None = None
    record_date: str | None = None
    source: str | None = None
    source_url: str | None = None
    detail: str | None = None


class RouterResult(BaseModel):
    status: StageStatus
    latency_ms: int = Field(default=0, ge=0)
    decision: RouterDecision | None = None
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    reason: str | None = None


class StepSources(BaseModel):
    """Tracks which evidence source established each taxonomic level."""

    manufacturer: StepSource | None = None
    family: StepSource | None = None
    variant: StepSource | None = None


class FinalResult(BaseModel):
    status: StageStatus
    method: SynthesisMethod
    decided_by: DecidedBy
    answer_kind: AnswerKind
    aircraft_type: str
    variant: str | None = None
    family: str | None = None
    manufacturer: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence_label: ConfidenceLabel
    is_uncertain: bool = False
    has_conflict: bool = False
    step_sources: StepSources = Field(default_factory=StepSources)
    reasoning: str
    model_name: str | None = None
    escalated: bool = False
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    estimated_cost_usd: float | None = Field(default=None, ge=0.0)
    latency_ms: int = Field(default=0, ge=0)


class PipelineMeta(BaseModel):
    model: str
    total_latency_ms: int = Field(ge=0)
    low_confidence_threshold: float = Field(ge=0.0, le=1.0)
    family_confidence_threshold: float = Field(ge=0.0, le=1.0)
    high_confidence_threshold: float = Field(ge=0.0, le=1.0)


class PredictResponse(BaseModel):
    schema_version: Literal[2] = 2
    request_id: str
    filename: str
    is_stub: bool
    crop_applied: bool = False
    user_registration: str | None = None
    pipeline: PipelineMeta
    vit: VitResult
    ocr: OcrResult
    registry: RegistryResult
    router: RouterResult
    final: FinalResult


class HealthStages(BaseModel):
    vit: StageStatus
    ocr: StageStatus
    registry: StageStatus
    router: StageStatus
    synthesis: StageStatus


class HealthResponse(BaseModel):
    status: Literal["ok"]
    model: str
    is_stub: bool
    img_size: int | None
    num_classes: int
    low_confidence_threshold: float
    family_confidence_threshold: float
    high_confidence_threshold: float
    stages: HealthStages
    llm_model: str | None = None  # set when an LLM gives the final answer


class CatalogEntry(BaseModel):
    variant: str
    label: str
    family: str
    manufacturer: str
    fgvc_variant: str | None
    in_model: bool
    aliases: list[str]


class CatalogResponse(BaseModel):
    model: str
    total_classes: int
    supported_count: int
    upcoming_count: int
    manufacturers: list[str]
    classes: list[CatalogEntry]


class FeedbackRequest(BaseModel):
    request_id: str = Field(min_length=4, max_length=64)
    verdict: Literal["correct", "wrong"]
    predicted_type: str | None = Field(default=None, max_length=120)
    correct_variant: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=240)


class FeedbackResponse(BaseModel):
    status: Literal["recorded"]
    request_id: str
    verdict: Literal["correct", "wrong"]
