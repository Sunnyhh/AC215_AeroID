"""Extra photos for the Play game, kept on this machine only.

The game normally shows the CC0 photos shipped with the frontend. The dataset's own photos
are licensed for research and must not be published, so they are never in git or in an
image: src/frontend/play-photos/sample_dataset.py puts a random sample in <data>/play/, and
these routes serve it. Where that folder does not exist (Cloud Run, a fresh clone) the list
is empty and the game uses the CC0 photos.
"""

import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from aeroid_app.model import data_dir

router = APIRouter()


def play_dir() -> Path:
    return data_dir() / "play"


@router.get("/play/rounds")
def play_rounds() -> list[dict]:
    path = play_dir() / "rounds.json"
    return json.loads(path.read_text())["rounds"] if path.is_file() else []


@router.get("/play/photos/{name}")
def play_photo(name: str) -> FileResponse:
    path = play_dir() / name
    if not re.fullmatch(r"\d+\.jpg", name) or not path.is_file():
        raise HTTPException(404, "No such photo.")
    return FileResponse(path, media_type="image/jpeg")
