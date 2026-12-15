"""Picking the registration out of OCR text (ocr.py), and the OCR and registry stages.

No OCR engine runs here: the stages are given a fake reader that returns prepared texts,
so these tests are fast and need no model files. The cases come from real photos in the
read-rate experiment (experiments/ocr_read_rate).
"""

import pytest
from test_pipeline import FakeVisionStage

from aeroid_app.ocr import (
    OcrText,
    is_strong,
    known_neighbours,
    pick_registration,
    pieces,
)
from aeroid_app.pipeline.orchestrator import build_pipeline, get_pipeline
from aeroid_app.pipeline.stages import (
    OpenSkyRegistryStage,
    PipelineContext,
    RapidOcrStage,
    UnconfiguredOcrStage,
    UnconfiguredRegistryStage,
)


def text(value: str, score: float = 0.99, height: float = 40.0) -> OcrText:
    return OcrText(text=value, score=score, height=height, box=(0.5, 0.5, 0.1, 0.05))


class FakeReader:
    def __init__(self, *texts: OcrText):
        self.texts = list(texts)
        self.seen: bytes | None = None

    def read(self, image_bytes: bytes) -> list[OcrText]:
        self.seen = image_bytes
        return self.texts


def context(reader_texts=(), **kwargs) -> PipelineContext:
    del reader_texts
    return PipelineContext(request_id="req-1", image_bytes=b"photo", filename="photo.jpg", **kwargs)


# ---------- The picking rules ----------
def test_a_registration_in_the_registry_is_picked():
    pick = pick_registration([text("CHINA SOUTHERN"), text("B-1737", 0.97), text("BOEING 737-800")])
    assert pick is not None and (pick.registration, pick.how) == ("B-1737", "registry")


def test_a_plain_word_is_never_turned_into_a_registration():
    # D-ELTA is a real aircraft in the table, and DELTA is painted on every Delta jet.
    assert not is_strong("DELTA") and not is_strong("BOEING") and not is_strong("HSBC")
    pick = pick_registration([text("DELTA", 1.0, 300.0), text("N415DX", 1.0, 60.0)])
    assert pick is not None and pick.registration == "N415DX"
    assert pick_registration([text("DELTA", 1.0, 300.0)]) is None
    assert pick_registration([text("JUNEYAO AIR"), text("BOEING 787-9"), text("HSBC")]) is None


def test_hyphenless_american_and_split_registrations_are_read():
    assert pick_registration([text("N719AN 11")]).registration == "N719AN"
    assert "N773AN" in pieces("N773 AN")
    assert pick_registration([text("=YL-CSB", 0.95)]).registration == "YL-CSB"


def test_one_wrong_character_is_corrected_from_the_registry():
    # Atlas Air's fleet is registered in a run, so N363GT has several known neighbours;
    # only N863GT differs by characters that look alike (3 and 8).
    neighbours = known_neighbours("N363GT")
    assert len(neighbours) > 1 and neighbours["N863GT"] is True
    assert [reg for reg, alike in neighbours.items() if alike] == ["N863GT"]
    pick = pick_registration([text("ATLASAIR"), text("N363GT", 0.76)])
    assert pick is not None and (pick.registration, pick.how) == ("N863GT", "near")
    pick = pick_registration([text("9N-MAB", 0.9)])
    assert pick is not None and (pick.registration, pick.how) == ("9M-MAB", "near")


def test_lookalike_misreads_are_corrected_even_when_the_ocr_is_sure():
    assert pick_registration([text("9K-A0C", 0.99)]).registration == "9K-AOC"   # zero for O
    assert pick_registration([text("B-30ID", 1.0)]).registration == "B-301D"    # I for one


def test_short_hyphenated_registrations_are_read():
    assert is_strong("B-LJB") and not is_strong("N5E")
    assert pick_registration([text("CATHAY PACIFIC CARGO"), text("B-LJB", 1.0)]).registration == "B-LJB"


def test_text_that_is_not_shaped_like_a_registration_is_never_corrected_into_one():
    # A container number and a fleet number, each one character from some known aircraft.
    assert pick_registration([text("28380", 0.70), text("AKH 46851BA", 0.96)]) is None


def test_a_confident_read_is_kept_even_if_the_registry_does_not_know_it():
    pick = pick_registration([text("F-WZZZ", 0.99)])
    assert pick is not None and (pick.registration, pick.how) == ("F-WZZZ", "pattern")


def test_an_unsure_unknown_read_is_dropped():
    assert pick_registration([text("F-WZZZ", 0.6)]) is None
    assert pick_registration([text("N5E", 0.99)]) is None  # too short to trust
    assert pick_registration([]) is None


def test_the_largest_lettering_wins_between_two_known_aircraft():
    main, background = text("B-1737", 0.95, 80.0), text("G-EUPT", 0.99, 15.0)
    assert pick_registration([background, main]).registration == "B-1737"


# ---------- The OCR stage ----------
def test_ocr_stage_reports_the_registration_and_reads_the_original_bytes():
    reader = FakeReader(text("CHINA SOUTHERN"), text("B-1737", 0.97))
    result = RapidOcrStage(reader).run(context())
    assert reader.seen == b"photo"
    assert (result.status, result.registration, result.raw_text) == ("ok", "B-1737", "B-1737")
    assert result.confidence == pytest.approx(0.97) and result.bbox is not None
    assert [c.text for c in result.candidates] == ["CHINA SOUTHERN", "B-1737"]


def test_ocr_stage_says_so_when_nothing_is_readable():
    result = RapidOcrStage(FakeReader(text("DELTA"))).run(context())
    assert result.status == "no_match" and result.registration is None


def test_ocr_stage_explains_a_corrected_read():
    result = RapidOcrStage(FakeReader(text("N363GT", 0.76))).run(context())
    assert result.registration == "N863GT" and "N363GT" in result.detail


# ---------- The registry stage ----------
def run_registry(registration: str | None, vision: FakeVisionStage | None = None):
    ctx = context()
    ctx.vit = (vision or FakeVisionStage()).run(ctx)
    ctx.ocr = RapidOcrStage(FakeReader(*([text(registration)] if registration else []))).run(ctx)
    return OpenSkyRegistryStage(model_classes={"737-800", "737-900", "A319", "777-200"}).run(ctx)


def test_registry_confirms_what_the_photo_shows():
    result = run_registry("B-1737")
    assert (result.status, result.aircraft_type, result.agreement) == ("ok", "737-800", "variant")
    assert result.matches_vit is True and result.is_demo is False and result.source == "opensky_snapshot"


def test_registry_reports_an_unknown_registration():
    result = run_registry("F-WZZZ")
    assert result.status == "no_match" and result.aircraft_type is None


def test_registry_is_skipped_without_a_registration():
    assert run_registry(None).status == "skipped"


def test_registry_names_every_type_when_the_table_cannot_tell_them_apart():
    result = run_registry("N773AN")  # listed as 777-200 or 777-200ER
    assert result.status == "ok" and result.aircraft_type in {"777-200", "777-200ER"}
    assert "777-200ER" in result.detail


def test_conflicting_registry_records_are_settled_by_the_family_the_photo_shows():
    # B-30E3 is in the table as both a 737 MAX 8 and an A321neo. Neither is a type the
    # classifier knows, but its family guess (A320 family) points to the A321neo.
    airbus = FakeVisionStage(variant="A321", family="A320", manufacturer="Airbus", confidence=0.4, family_confidence=0.8)
    result = run_registry("B-30E3", vision=airbus)
    assert result.aircraft_type == "A321neo" and "737 MAX 8" in result.detail
    boeing = FakeVisionStage(variant="737-800", family="Boeing 737", manufacturer="Boeing", confidence=0.4, family_confidence=0.8)
    assert run_registry("B-30E3", vision=boeing).aircraft_type == "737 MAX 8"


# ---------- The whole pipeline ----------
def test_registration_settles_the_variant_the_photo_could_not():
    """The China Southern 737 from the showcase: the photo alone gives "737 family"."""
    pipeline = build_pipeline(None)
    pipeline.vision = FakeVisionStage(confidence=0.57, family_confidence=0.70)
    pipeline.is_stub = False
    pipeline.ocr = RapidOcrStage(FakeReader(text("CHINA SOUTHERN"), text("B-1737", 0.97)))
    pipeline.registry = OpenSkyRegistryStage(model_classes={"737-800", "737-900", "737-700"})
    response = pipeline.run(b"photo", "b-1737.jpg")
    assert response.ocr.registration == "B-1737"
    assert response.registry.aircraft_type == "737-800"
    assert (response.final.answer_kind, response.final.aircraft_type) == ("variant", "Boeing 737-800")
    assert response.final.decided_by == "registry"


def test_photo_alone_decides_when_no_registration_is_read():
    pipeline = build_pipeline(None)
    pipeline.vision = FakeVisionStage(confidence=0.57, family_confidence=0.70)
    pipeline.is_stub = False
    pipeline.ocr = RapidOcrStage(FakeReader(text("CHINA SOUTHERN")))
    pipeline.registry = OpenSkyRegistryStage()
    response = pipeline.run(b"photo", "plane.jpg")
    assert response.registry.status == "skipped"
    assert (response.final.answer_kind, response.final.decided_by) == ("family", "vit")


def test_registry_wins_when_the_photo_is_unsure_but_a_confident_photo_raises_a_conflict():
    def run(confidence: float):
        pipeline = build_pipeline(None)
        pipeline.vision = FakeVisionStage(variant="A319", family="A320", manufacturer="Airbus",
                                          confidence=confidence, family_confidence=confidence + 0.1)
        pipeline.is_stub = False
        pipeline.ocr = RapidOcrStage(FakeReader(text("B-1737", 0.97)))
        pipeline.registry = OpenSkyRegistryStage(model_classes={"737-800", "A319", "A320"})
        return pipeline.run(b"photo", "plane.jpg").final

    unsure = run(0.07)
    assert (unsure.aircraft_type, unsure.decided_by, unsure.has_conflict) == ("Boeing 737-800", "registry", False)
    confident = run(0.60)
    assert confident.answer_kind == "conflict" and confident.has_conflict is True


# ---------- Switching the stages on ----------
def test_stages_are_off_unless_asked_for(monkeypatch):
    monkeypatch.delenv("AEROID_OCR_PROVIDER", raising=False)
    monkeypatch.delenv("AEROID_REGISTRY_PROVIDER", raising=False)
    get_pipeline.cache_clear()
    pipeline = get_pipeline()
    assert isinstance(pipeline.ocr, UnconfiguredOcrStage)
    assert isinstance(pipeline.registry, UnconfiguredRegistryStage)
    get_pipeline.cache_clear()


def test_registry_provider_setting_switches_the_real_table_on(monkeypatch):
    monkeypatch.setenv("AEROID_REGISTRY_PROVIDER", "opensky")
    get_pipeline.cache_clear()
    assert isinstance(get_pipeline().registry, OpenSkyRegistryStage)
    get_pipeline.cache_clear()
