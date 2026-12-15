"""The LLM step (llm.py and pipeline/llm_synthesis.py).

No request leaves the machine: the stage is given a fake judge that returns a prepared
reply, so these tests are free and run offline.
"""

import io

import pytest
from PIL import Image
from test_ocr import FakeReader, text
from test_pipeline import FakeVisionStage

from aeroid_app import llm
from aeroid_app.pipeline.llm_synthesis import LlmSynthesisStage
from aeroid_app.pipeline.orchestrator import build_pipeline, get_pipeline
from aeroid_app.pipeline.stages import (
    OpenSkyRegistryStage,
    RapidOcrStage,
    VitDirectSynthesisStage,
)


def photo() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (3000, 2000), (90, 120, 160)).save(out, "JPEG")
    return out.getvalue()


class FakeJudge:
    model = "fake-flash-lite"

    def __init__(self, aircraft_type: str = "Boeing 787-9", confidence: str = "high",
                 reason: str = "The raked wingtips and engine chevrons show a 787-9.", error: Exception | None = None):
        self.reply = llm.LlmReply(aircraft_type, confidence, reason, input_tokens=1200, output_tokens=70)
        self.error = error
        self.calls: list[tuple[bytes, str]] = []

    def ask(self, photo_jpeg: bytes, prompt: str) -> llm.LlmReply:
        self.calls.append((photo_jpeg, prompt))
        if self.error:
            raise self.error
        return self.reply


def run(judge: FakeJudge, *, vision: FakeVisionStage | None = None, ocr_texts=(), daily_limit: int = 500):
    pipeline = build_pipeline(None, synthesis=LlmSynthesisStage(judge, daily_limit=daily_limit))
    pipeline.vision = vision or FakeVisionStage(confidence=0.57, family_confidence=0.70)
    pipeline.is_stub = False
    pipeline.ocr = RapidOcrStage(FakeReader(*ocr_texts))
    pipeline.registry = OpenSkyRegistryStage(model_classes={"737-800", "737-900", "737-700", "A319", "A320"})
    return pipeline, pipeline.run(photo(), "plane.jpg")


# ---------- The pieces ----------
def test_photo_is_shrunk_before_it_is_sent():
    with Image.open(io.BytesIO(llm.shrink_photo(photo()))) as small:
        assert max(small.size) == llm.PHOTO_MAX_SIDE and small.format == "JPEG"


def test_prompt_carries_the_evidence_and_the_known_types():
    prompt = llm.build_prompt(guesses=[("Boeing 737-800", 0.57), ("Boeing 737-700", 0.05)],
                              family=("Boeing 737", 0.70), registration="B-1737",
                              registration_note="Read from the photo and found in the registry.",
                              registry_type="737-800", registry_note=None)
    assert "1. Boeing 737-800 (57%)" in prompt and "Boeing 737 (70%)" in prompt
    assert "B-1737" in prompt and "Registry record for that registration: 737-800" in prompt
    assert "Boeing 787-9" in prompt and "Airbus A350-900" in prompt   # newer types are offered too
    nothing = llm.build_prompt(guesses=[("Fokker 70", 0.07)], family=None, registration=None,
                               registration_note=None, registry_type=None, registry_note=None)
    assert "none could be read" in nothing and "not looked up" in nothing


def test_reply_parsing_and_cost_estimate():
    reply = llm.parse_reply('{"aircraft_type": " Boeing 787-9 ", "confidence": "High", "reason": "Raked  wingtips."}', 1000, 100)
    assert (reply.aircraft_type, reply.confidence, reply.reason) == ("Boeing 787-9", "high", "Raked wingtips.")
    assert reply.estimated_cost_usd == pytest.approx(0.00055)
    with pytest.raises(ValueError):
        llm.parse_reply("I think it is a Boeing")
    with pytest.raises(ValueError):
        llm.parse_reply('{"confidence": "high"}')


def test_daily_limit_stops_after_the_allowance():
    limit = llm.DailyLimit(2)
    assert [limit.take(), limit.take(), limit.take()] == [True, True, False]


# ---------- The stage inside the pipeline ----------
def test_llm_names_a_type_the_classifier_does_not_know():
    judge = FakeJudge("Boeing 787-9")
    _pipeline, response = run(judge)   # no registration read; the classifier alone says "737 family"
    final = response.final
    assert (final.aircraft_type, final.method, final.decided_by) == ("Boeing 787-9", "llm_synthesis", "llm")
    assert (final.variant, final.family, final.answer_kind) == ("787-9", "Boeing 787", "variant")
    assert final.reasoning == judge.reply.reason and final.model_name == "fake-flash-lite"
    assert (final.input_tokens, final.output_tokens) == (1200, 70) and final.estimated_cost_usd > 0
    sent_photo, prompt = judge.calls[0]
    assert len(sent_photo) < len(photo()) and "none could be read" in prompt


def test_registry_and_photo_agreeing_is_not_overruled_by_the_llm():
    judge = FakeJudge("Boeing 737-900", reason="It looks long enough to be a 737-900.")
    _pipeline, response = run(judge, ocr_texts=[text("B-1737", 0.97)])
    final = response.final
    assert (final.aircraft_type, final.decided_by, final.method) == ("Boeing 737-800", "registry", "registry_verified")
    assert "737-900" not in final.reasoning          # a disagreeing explanation is not shown
    assert final.model_name == "fake-flash-lite"     # the call was still made and recorded


def test_llm_explains_the_answer_when_it_agrees_with_the_registry():
    judge = FakeJudge("Boeing 737-800", reason="B-1737 is registered as a 737-800 and the photo matches.")
    _pipeline, response = run(judge, ocr_texts=[text("B-1737", 0.97)])
    assert response.final.aircraft_type == "Boeing 737-800" and response.final.reasoning == judge.reply.reason


def test_llm_settles_a_disagreement_between_photo_and_registration():
    # The photo looks like an Airbus, the registration read belongs to a 737-800.
    vision = FakeVisionStage(variant="A319", family="A320", manufacturer="Airbus", confidence=0.6, family_confidence=0.8)
    assert run(FakeJudge(error=RuntimeError("down")), vision=vision,
               ocr_texts=[text("B-1737", 0.97)])[1].final.answer_kind == "conflict"   # the rule alone
    judge = FakeJudge("Airbus A319", reason="The photo clearly shows an A319; the registration was misread.")
    _pipeline, response = run(judge, vision=vision, ocr_texts=[text("B-1737", 0.97)])
    assert (response.final.aircraft_type, response.final.decided_by) == ("Airbus A319", "llm")
    assert response.final.has_conflict is False


@pytest.mark.parametrize("judge", [
    FakeJudge("uncertain"),                      # the LLM is not sure
    FakeJudge("Concorde Mk II"),                 # a type the app has no name for
    FakeJudge(error=TimeoutError("too slow")),   # the call failed
])
def test_rule_based_answer_is_kept_when_the_llm_cannot_decide(judge):
    pipeline, response = run(judge)
    rules = VitDirectSynthesisStage()
    assert response.final.aircraft_type == "Boeing 737 family" and response.final.decided_by == "vit"
    assert response.final.method == "vit_direct" and isinstance(pipeline.synthesis.rules, type(rules))


def test_daily_limit_falls_back_to_the_rules_without_calling_the_llm():
    judge = FakeJudge("Boeing 787-9")
    pipeline, first = run(judge, daily_limit=1)
    second = pipeline.run(photo(), "again.jpg")
    assert first.final.decided_by == "llm" and second.final.decided_by == "vit"
    assert len(judge.calls) == 1


# ---------- Switching it on ----------
def test_llm_is_off_unless_asked_for_and_health_says_which_model(monkeypatch):
    monkeypatch.delenv("AEROID_LLM_PROVIDER", raising=False)
    get_pipeline.cache_clear()
    assert get_pipeline().llm_model is None
    get_pipeline.cache_clear()
    pipeline, _response = run(FakeJudge())
    assert pipeline.llm_model == "fake-flash-lite"


# ---------- Streaming progress (/predict/stream) ----------
def test_stages_are_announced_as_they_finish_and_before_the_final_answer():
    seen: list[str] = []
    pipeline = build_pipeline(None, synthesis=LlmSynthesisStage(FakeJudge("Boeing 737-800")))
    pipeline.vision = FakeVisionStage(confidence=0.57, family_confidence=0.70)
    pipeline.is_stub = False
    pipeline.ocr = RapidOcrStage(FakeReader(text("B-1737", 0.97)))
    pipeline.registry = OpenSkyRegistryStage(model_classes={"737-800"})
    response = pipeline.run(photo(), "plane.jpg", on_stage=lambda name, result: seen.append(f"{name}:{result.status}"))
    assert sorted(seen[:2]) == ["ocr:ok", "vit:ok"] and seen[2] == "registry:ok"
    assert response.final.aircraft_type == "Boeing 737-800"
