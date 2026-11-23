"""Read an aircraft's registration off a photo.

Two parts:

  RapidOcrReader      runs the RapidOCR engine and returns every piece of text in the photo.
  pick_registration   chooses the registration among those texts. OCR returns the airline
                      name, slogans and lettering as well, so the choice needs rules.

The rules were worked out on our own labelled photos; see experiments/ocr_read_rate, which
imports them from here so the experiment always scores what the app actually does.
"""

import io
import string
import threading
from dataclasses import dataclass

from aeroid_app.registration import normalize
from aeroid_app.registration_types import lookup

TRUSTED_SCORE = 0.95   # OCR confidence at which a well-formed read is taken as it is
MINIMUM_SCORE = 0.80   # below this, a read that the registry cannot confirm is not used
MINIMUM_LENGTH = 5     # characters, hyphen not counted: shorter reads are too easy to get by chance
ALPHABET = string.ascii_uppercase + string.digits

# RapidOCR shrinks a photo to this many pixels on its longer side before looking for text.
# Lower values are faster but lose registrations: on 40 of our photos, detecting at 1280 px
# read 22 where 2000 px read 31 (see experiments/ocr_read_rate/README.md). So it stays.
ENGINE_MAX_SIDE = 2000

# Characters that OCR confuses because they look alike. Used to choose between several
# known aircraft that are each one character away from what was read.
LOOKALIKES = {frozenset(pair) for pair in (
    "0O", "0D", "0Q", "OD", "OQ", "1I", "1L", "IL", "17", "2Z", "38", "5S", "6G", "8B", "MN", "UV", "CG",
)}


@dataclass(frozen=True)
class OcrText:
    """One piece of text found in a photo."""

    text: str
    score: float                      # the engine's confidence, 0-1
    height: float                     # text height in pixels: the main aircraft's lettering is the largest
    box: tuple[float, float, float, float] | None = None  # x, y, width, height as fractions of the photo


@dataclass(frozen=True)
class Pick:
    registration: str   # stored form, e.g. "G-EUPT" or "N415DX"
    how: str            # "registry", "pattern" or "near" (see pick_registration)
    source: OcrText     # the text it came from


def pieces(text: str) -> set[str]:
    """Parts of one OCR text that could be a registration: each word, and neighbouring
    words joined (OCR sometimes splits "N773" and "AN")."""
    words = text.upper().replace("|", "I").split()
    joined = {"".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, min(i + 3, len(words)) + 1)}
    return {w.strip(".,:;()[]'\"=") for w in joined}


def is_strong(piece: str) -> bool:
    """A registration as painted has a digit (N415DX, B-1737) or a hyphen (G-EUPT). A plain
    word has neither, and must not be turned into one: DELTA is not D-ELTA."""
    compact = piece.replace("-", "")
    if "-" in piece:
        return len(compact) >= MINIMUM_LENGTH - 1   # B-LJB (Hong Kong) has four characters
    return len(compact) >= MINIMUM_LENGTH and any(ch.isdigit() for ch in piece)


def as_registration(piece: str) -> str | None:
    """The stored form (G-EUPT, N773AN) if the piece fits a national pattern, else None."""
    try:
        stored, recognised = normalize(piece)
    except ValueError:
        return None
    return stored if recognised else None


def known_neighbours(piece: str) -> dict[str, bool]:
    """Known airframes that differ from the piece in exactly one character.

    Maps each to whether the differing characters look alike (3 and 8, M and N)."""
    found: dict[str, bool] = {}
    for i, original in enumerate(piece):
        if original == "-":
            continue
        for ch in ALPHABET:
            if ch != original:
                reg = as_registration(piece[:i] + ch + piece[i + 1:])
                if reg and lookup(reg):
                    found[reg] = found.get(reg, False) or frozenset((original, ch)) in LOOKALIKES
    return found


def corrected(piece: str, *, lookalike_only: bool) -> str | None:
    """The one known airframe this misread piece most plausibly is, or None when unclear.

    Airline fleets are registered in runs (N361GT, N362GT, N363GT ...), so a read often has
    several known neighbours. With `lookalike_only` it is corrected only when exactly one
    neighbour differs by look-alike characters (3 and 8, 0 and O). Otherwise it is also
    corrected when it has a single neighbour of any kind.
    """
    neighbours = known_neighbours(piece)
    alike = [reg for reg, looks_alike in neighbours.items() if looks_alike]
    if len(alike) == 1:
        return alike[0]
    if not lookalike_only and not alike and len(neighbours) == 1:
        return next(iter(neighbours))
    return None


def pick_registration(texts: list[OcrText]) -> Pick | None:
    """Choose one registration from the OCR texts, or None.

    Only "strong" pieces are considered (see is_strong). Larger, more confident text wins
    within a step, because the main aircraft's registration is the biggest one in the photo.

    Every candidate must also fit a national registration pattern (see registration.py).

    1. registry   it is a known airframe in our registry table
    2. near       not known, but exactly one known airframe differs from it by a look-alike
                  character: 9K-A0C is read for 9K-AOC, B-30ID for B-301D
    3. pattern    the OCR is very sure of it; the table does not know every aircraft, so
                  it is taken as read
    4. near       not known, and exactly one known airframe is one character away
    5. pattern    moderate OCR confidence

    Returning None is deliberate when nothing qualifies: a wrong registration is worse than
    none, because the registry would then name the wrong aircraft with confidence.
    """
    found = sorted(((piece, item) for item in texts for piece in pieces(item.text) if is_strong(piece)),
                   key=lambda pair: -(pair[1].score * pair[1].height))
    fits = [(piece, reg, item) for piece, item in found if (reg := as_registration(piece))]
    for _piece, reg, item in fits:
        if lookup(reg):
            return Pick(reg, "registry", item)
    for piece, _reg, item in fits:
        if fixed := corrected(piece, lookalike_only=True):
            return Pick(fixed, "near", item)
    for _piece, reg, item in fits:
        if item.score >= TRUSTED_SCORE:
            return Pick(reg, "pattern", item)
    for piece, _reg, item in fits:
        if fixed := corrected(piece, lookalike_only=False):
            return Pick(fixed, "near", item)
    for _piece, reg, item in fits:
        if item.score >= MINIMUM_SCORE:
            return Pick(reg, "pattern", item)
    return None


class RapidOcrReader:
    """The RapidOCR engine (PaddleOCR models on ONNX Runtime, CPU only).

    The engine is created once and reused. Calls are serialised with a lock because several
    requests can be in flight at the same time.
    """

    def __init__(self):
        from rapidocr import RapidOCR

        self._engine = RapidOCR()
        self._lock = threading.Lock()

    def read(self, image_bytes: bytes) -> list[OcrText]:
        """Every text in the photo. Raises OSError/ValueError when the bytes are not an image."""
        import numpy as np
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(image_bytes)) as photo:
            # The engine works on at most ENGINE_MAX_SIDE pixels, so a larger JPEG is decoded
            # at a reduced size (never below that), which is much faster than a full decode.
            photo.draft("RGB", (ENGINE_MAX_SIDE, ENGINE_MAX_SIDE))
            rgb = np.asarray(ImageOps.exif_transpose(photo).convert("RGB"))
        return self.read_array(rgb)

    def read_array(self, rgb) -> list[OcrText]:
        """Every text in an RGB image array (used directly by the read-rate experiment)."""
        import numpy as np

        height, width = rgb.shape[:2]
        with self._lock:
            result = self._engine(rgb[:, :, ::-1].copy())  # RapidOCR follows OpenCV: blue-green-red
        if result.txts is None:
            return []
        texts = []
        for text, score, quad in zip(result.txts, result.scores, result.boxes, strict=True):
            points = np.asarray(quad, dtype=float)
            left, top = points[:, 0].min(), points[:, 1].min()
            right, bottom = points[:, 0].max(), points[:, 1].max()
            box = (max(left / width, 0.0), max(top / height, 0.0),
                   min((right - left) / width, 1.0), min((bottom - top) / height, 1.0))
            texts.append(OcrText(
                text=text, score=float(score),
                height=round(float(np.linalg.norm(points[0] - points[3])), 1),
                box=box if box[2] > 0 and box[3] > 0 else None,
            ))
        return texts
