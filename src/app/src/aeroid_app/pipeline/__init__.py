"""Modular, contract-first inference pipeline for AeroID.

Stages:
  1. VisionStage    - ViT fine-grained aircraft classifier (active)
  2. OcrStage       - Tail-number / registration OCR (runs in parallel with ViT when configured)
  3. RegistryStage  - Aircraft registration lookup (skipped when OCR finds no registration)
  4. RouterStage    - Learned accuracy-vs-cost router (decides auto-accept vs LLM escalation)
  5. SynthesisStage - Evidence reconciliation (deterministic fallback now, LLM ready)
"""

from aeroid_app.pipeline.orchestrator import (
    AeroIdPipeline,
    build_pipeline,
    get_pipeline,
)
from aeroid_app.pipeline.schemas import (
    AgreementKind,
    AnswerKind,
    CatalogEntry,
    CatalogResponse,
    ConfidenceLabel,
    ConfidenceTier,
    CropBox,
    DecidedBy,
    FeedbackRequest,
    FeedbackResponse,
    FinalResult,
    HealthResponse,
    HealthStages,
    OcrCandidate,
    OcrResult,
    PipelineMeta,
    PredictResponse,
    RegistryResult,
    RouterDecision,
    RouterResult,
    StageStatus,
    SynthesisMethod,
    VitCandidate,
    VitResult,
)
from aeroid_app.pipeline.stages import (
    DemoRegistryStage,
    OcrStage,
    PipelineContext,
    RegistryStage,
    RouterStage,
    SynthesisStage,
    UnconfiguredOcrStage,
    UnconfiguredRegistryStage,
    UnconfiguredRouterStage,
    VisionStage,
    VitDirectSynthesisStage,
    VitVisionStage,
    compute_registry_agreement,
)

__all__ = [
    "AeroIdPipeline",
    "AgreementKind",
    "AnswerKind",
    "CatalogEntry",
    "CatalogResponse",
    "ConfidenceLabel",
    "ConfidenceTier",
    "CropBox",
    "DecidedBy",
    "DemoRegistryStage",
    "FeedbackRequest",
    "FeedbackResponse",
    "FinalResult",
    "HealthResponse",
    "HealthStages",
    "OcrCandidate",
    "OcrResult",
    "OcrStage",
    "PipelineContext",
    "PipelineMeta",
    "PredictResponse",
    "RegistryResult",
    "RegistryStage",
    "RouterDecision",
    "RouterResult",
    "RouterStage",
    "StageStatus",
    "SynthesisMethod",
    "SynthesisStage",
    "UnconfiguredOcrStage",
    "UnconfiguredRegistryStage",
    "UnconfiguredRouterStage",
    "VisionStage",
    "VitCandidate",
    "VitDirectSynthesisStage",
    "VitResult",
    "VitVisionStage",
    "build_pipeline",
    "compute_registry_agreement",
    "get_pipeline",
]
