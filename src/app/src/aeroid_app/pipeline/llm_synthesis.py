"""The final pipeline step when the LLM is switched on (AEROID_LLM_PROVIDER=gemini).

On every photo the LLM gets the photo and the evidence from the classifier, the OCR and
the registry, and names the aircraft type with a one-sentence reason.

The rule-based answer (VitDirectSynthesisStage) is still worked out first, and is what
the user gets whenever the LLM cannot be used: the call fails or times out, the daily
limit is reached, the reply names a type the app does not know, or the LLM says it is
not sure. So the app never depends on the LLM being available.

One case is not left to the LLM: when the registry record and the photo already agree,
the registry's type stands, and the LLM only supplies the explanation.
"""

import time

from aeroid_app import llm, taxonomy
from aeroid_app.log import log_event
from aeroid_app.pipeline.schemas import FinalResult, StageStatus, StepSources
from aeroid_app.pipeline.stages import PipelineContext, VitDirectSynthesisStage


class LlmSynthesisStage:
    stage_status: StageStatus = "ok"

    def __init__(self, judge, *, daily_limit: int = 500):
        """`judge` is anything with `.model` and `.ask(photo_jpeg, prompt) -> LlmReply`."""
        self.judge = judge
        self.model_name: str = judge.model
        self.limit = llm.DailyLimit(daily_limit)
        self.rules = VitDirectSynthesisStage()

    def _prompt(self, ctx: PipelineContext) -> str:
        vit, ocr, registry = ctx.vit, ctx.ocr, ctx.registry
        assert vit is not None
        has_family = vit.family != "unknown"
        has_record = registry is not None and registry.status in {"ok", "stub"} and registry.aircraft_type
        return llm.build_prompt(
            guesses=[(c.label, c.confidence) for c in vit.top_k[:5]] or [(vit.label, vit.confidence)],
            family=(taxonomy.family_display_name(vit.family, vit.manufacturer), vit.family_confidence)
            if has_family else None,
            registration=ocr.registration if ocr else None,
            registration_note=ocr.detail if ocr and ocr.registration else None,
            registry_type=registry.aircraft_type if has_record else None,
            registry_note=registry.detail if has_record else None,
        )

    def run(self, ctx: PipelineContext) -> FinalResult:
        start = time.perf_counter()
        baseline = self.rules.run(ctx)   # the rule-based answer; also the fallback

        if not self.limit.take():
            log_event("llm_skipped", severity="WARNING", reason="daily_limit", request_id=ctx.request_id)
            return baseline
        try:
            reply = self.judge.ask(llm.shrink_photo(ctx.image_bytes), self._prompt(ctx))
        except Exception as error:  # noqa: BLE001 — any LLM failure falls back to the rules
            log_event("llm_failed", severity="WARNING", request_id=ctx.request_id, error=repr(error))
            return baseline

        usage = {
            "model_name": self.model_name,
            "input_tokens": reply.input_tokens,
            "output_tokens": reply.output_tokens,
            "estimated_cost_usd": reply.estimated_cost_usd,
            "latency_ms": round((time.perf_counter() - start) * 1000),
        }
        entry = taxonomy.resolve_aircraft_type(reply.aircraft_type)
        said_uncertain = reply.aircraft_type.lower() == llm.UNCERTAIN
        log_event("llm_answer", request_id=ctx.request_id, answer=reply.aircraft_type,
                  known_type=entry is not None, rule_answer=baseline.aircraft_type, **usage)

        # Photo and registry already agree: the registry's type stands. The LLM's sentence
        # is used as the explanation only if it reached the same type.
        if baseline.method == "registry_verified":
            agrees = entry is not None and entry["variant"] == baseline.variant
            return baseline.model_copy(update={**usage, "reasoning": reply.reason if agrees else baseline.reasoning})

        # Not sure, or a type the app has no name for: keep the rule-based answer.
        if said_uncertain or entry is None:
            return baseline.model_copy(update=usage)

        registry_type = ctx.registry.mapped_variant if ctx.registry else None
        source = "registry" if registry_type == entry["variant"] else "photo"
        return FinalResult(
            status="ok",
            method="llm_synthesis",
            decided_by="llm",
            answer_kind="variant",
            aircraft_type=entry["label"],
            variant=entry["variant"],
            family=entry["family"],
            manufacturer=entry["manufacturer"],
            confidence=None,
            confidence_label=reply.confidence if reply.confidence in {"high", "medium", "low"} else "low",
            is_uncertain=False,
            has_conflict=False,
            step_sources=StepSources(manufacturer=source, family=source, variant=source),
            reasoning=reply.reason,
            escalated=True,
            **usage,
        )
