"""Lightweight user feedback store linked to prediction request_ids.

Stores user corrections as newline-delimited JSON under `<data_dir>/feedback/feedback.jsonl`
and emits a structured `prediction_feedback` log line so feedback can drive router training
and Milestone 5 retraining triggers without requiring the `/contribute` team passcode.
"""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from aeroid_app.model import data_dir


def clean_note(value: str | None, limit: int = 240) -> str | None:
    if not value:
        return None
    cleaned = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", value)).strip()[:limit]
    return cleaned or None


def feedback_file() -> Path:
    return data_dir() / "feedback" / "feedback.jsonl"


def append_feedback(record: dict) -> dict:
    payload = {
        **record,
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    path = feedback_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload) + "\n")
    return payload
