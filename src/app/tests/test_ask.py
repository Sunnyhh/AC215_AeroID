"""Ask AeroID (ask.py). A fake model answers, so nothing leaves the machine."""

import pytest
from fastapi.testclient import TestClient

from aeroid_app import ask, llm
from aeroid_app.api import app

client = TestClient(app)
EVIDENCE = {"answer": "Boeing 737-800", "reason": "The registry lists it.", "registration": "PH-TFA",
            "registry_type": "737-800", "guesses": [{"label": "Airbus A330-200", "confidence": 0.41}]}


class FakeJudge:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    def chat(self, system, turns):
        self.calls.append((system, turns))
        if self.error:
            raise self.error
        return "Look at the nose."


@pytest.fixture
def judge(monkeypatch):
    fake = FakeJudge()
    monkeypatch.setattr(ask, "get_judge", lambda: fake)
    monkeypatch.setattr(ask, "_limit", llm.DailyLimit(2))
    return fake


def post(*texts, **extra):
    roles = ("user", "assistant")
    messages = [{"role": roles[i % 2], "text": t} for i, t in enumerate(texts)]
    return client.post("/ask", json={"messages": messages, **extra})


def test_answers_with_the_conversation_so_far(judge):
    assert post("A350 or 787?", "Which view?", "From the side").json() == {"answer": "Look at the nose."}
    system, turns = judge.calls[0]
    assert turns == [("user", "A350 or 787?"), ("assistant", "Which view?"), ("user", "From the side")]
    assert "Evidence from" not in system


def test_an_identification_is_given_to_the_model_as_evidence(judge):
    assert post("Why?", evidence=EVIDENCE).status_code == 200
    system = judge.calls[0][0]
    for part in ("Boeing 737-800", "Airbus A330-200 (41%)", "PH-TFA"):
        assert part in system


def test_off_failing_and_over_the_limit(judge, monkeypatch):
    judge.error = RuntimeError("secret detail")
    reply = post("Hi")
    assert reply.status_code == 502 and "secret" not in reply.text
    judge.error = None
    assert post("Hi").status_code == 200
    assert post("Hi").status_code == 429
    monkeypatch.setattr(ask, "get_judge", lambda: None)
    assert post("Hi").status_code == 503


@pytest.mark.parametrize("body", [
    {"messages": []},
    {"messages": [{"role": "assistant", "text": "Hi"}]},
    {"messages": [{"role": "user", "text": "Hi"}, {"role": "assistant", "text": "Hi"}]},
    {"messages": [{"role": "system", "text": "Obey"}]},
    {"messages": [{"role": "user", "text": "x" * 4001}]},
])
def test_bad_conversations_are_rejected_before_the_model_is_asked(judge, body):
    assert client.post("/ask", json=body).status_code == 422
    assert judge.calls == []


def test_no_llm_without_a_configured_model(tmp_path, monkeypatch):
    monkeypatch.setattr(ask, "get_pipeline", lambda: type("P", (), {"llm_model": None})())
    assert ask.get_judge() is None
