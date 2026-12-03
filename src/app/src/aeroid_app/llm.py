"""The cheap LLM that gives the final answer: it sees the photo and the tools' evidence.

Three parts:

  GeminiJudge     sends one request to a Gemini model on Vertex AI and returns its reply.
  build_prompt    turns the pipeline's evidence (classifier guesses, the registration that
                  OCR read, the registry record) into the text the model is given.
  DailyLimit      caps the number of LLM calls per day, because the site is public.

The pipeline stage that uses these is LlmSynthesisStage in pipeline/llm_synthesis.py.
"""

import io
import json
import threading
from dataclasses import dataclass
from datetime import UTC, datetime

from aeroid_app import taxonomy

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_LOCATION = "global"   # this model is served from Vertex AI's global endpoint
PHOTO_MAX_SIDE = 1024         # the photo is shrunk before it is sent: fewer tokens, faster
TIMEOUT_MS = 15_000
UNCERTAIN = "uncertain"

# US dollars per million tokens for gemini-3.5-flash-lite, as listed by several pricing
# sites in November 2026 (not checked against Google's own page). Only used for the
# estimated cost shown in the technical details; billing is whatever Google charges.
PRICE_IN_PER_MILLION = 0.30
PRICE_OUT_PER_MILLION = 2.50

INSTRUCTIONS = f"""You identify the aircraft type in a photograph for AeroID.
You are given the photo and evidence from three tools: an image classifier, an OCR reader
that looks for the aircraft's registration, and a registry lookup of that registration.
Decide which aircraft type the photo shows.

Rules:
- Answer with exactly one name copied from the list of known types, or "{UNCERTAIN}".
- A registry record is the strongest evidence: it is the type that airframe is registered
  as. Prefer it, unless the photo clearly shows a different kind of aircraft. In that case
  the registration was probably misread, and you should say so.
- The classifier only knows 100 older types. For newer types (Boeing 787, Airbus A350,
  A320neo and others) its guesses are unreliable, so rely on what you can see in the photo.
- Variants of one family often differ only in length. Without a registry record, name a
  specific variant only if you can tell it apart; otherwise answer "{UNCERTAIN}".
- Never answer with a type that is not in the list.
- reason: one short sentence, at most 20 words, in plain words, saying which evidence
  decided it."""

REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "aircraft_type": {"type": "string"},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "reason": {"type": "string"},
    },
    "required": ["aircraft_type", "confidence", "reason"],
}


@dataclass(frozen=True)
class LlmReply:
    aircraft_type: str
    confidence: str
    reason: str
    input_tokens: int | None = None
    output_tokens: int | None = None

    @property
    def estimated_cost_usd(self) -> float | None:
        if self.input_tokens is None or self.output_tokens is None:
            return None
        return round((self.input_tokens * PRICE_IN_PER_MILLION
                      + self.output_tokens * PRICE_OUT_PER_MILLION) / 1_000_000, 6)


def shrink_photo(image_bytes: bytes) -> bytes:
    """A JPEG copy of the photo, at most PHOTO_MAX_SIDE pixels on its longer side."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(image_bytes)) as photo:
        small = ImageOps.exif_transpose(photo).convert("RGB")
        small.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
        out = io.BytesIO()
        small.save(out, "JPEG", quality=85)
        return out.getvalue()


def known_type_names() -> list[str]:
    """Every type the app has a name for (the 100 the classifier knows plus the newer ones)."""
    return [row["label"] for row in taxonomy.load_classes()]


def build_prompt(*, guesses: list[tuple[str, float]], family: tuple[str, float] | None,
                 registration: str | None, registration_note: str | None,
                 registry_type: str | None, registry_note: str | None) -> str:
    """The evidence as plain text. Everything in it comes from the tools, not from the user."""
    lines = ["Classifier's top guesses:"]
    lines += [f"  {rank}. {label} ({confidence:.0%})" for rank, (label, confidence) in enumerate(guesses, 1)]
    if family:
        lines.append(f"Classifier's family guess: {family[0]} ({family[1]:.0%})")
    if registration:
        lines.append(f"Registration read by OCR: {registration}" + (f" ({registration_note})" if registration_note else ""))
    else:
        lines.append("Registration read by OCR: none could be read")
    if registry_type:
        lines.append(f"Registry record for that registration: {registry_type}"
                     + (f" ({registry_note})" if registry_note else ""))
    elif registration:
        lines.append("Registry record for that registration: not found in the registry")
    else:
        lines.append("Registry record: not looked up, because no registration was read")
    lines.append("")
    lines.append("Known types: " + "; ".join(known_type_names()))
    return "\n".join(lines)


def parse_reply(text: str, input_tokens: int | None = None, output_tokens: int | None = None) -> LlmReply:
    """The model's JSON reply as an LlmReply. Raises ValueError when it is not usable."""
    try:
        data = json.loads(text)
        return LlmReply(
            aircraft_type=str(data["aircraft_type"]).strip(),
            confidence=str(data.get("confidence", "low")).strip().lower(),
            reason=" ".join(str(data["reason"]).split())[:400],
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise ValueError(f"unusable LLM reply: {text[:200]!r}") from error


class GeminiJudge:
    """One Gemini model on Vertex AI. Uses the service account on Cloud Run, or your
    `gcloud auth application-default login` on a laptop; no API key is stored."""

    def __init__(self, model: str = DEFAULT_MODEL, location: str = DEFAULT_LOCATION):
        import google.auth
        from google import genai

        _credentials, project = google.auth.default()
        self.model = model
        self._client = genai.Client(vertexai=True, project=project, location=location)

    def ask(self, photo_jpeg: bytes, prompt: str) -> LlmReply:
        from google.genai import types

        response = self._client.models.generate_content(
            model=self.model,
            contents=[types.Part.from_bytes(data=photo_jpeg, mime_type="image/jpeg"), prompt],
            config=types.GenerateContentConfig(
                system_instruction=INSTRUCTIONS,
                temperature=0,
                max_output_tokens=300,
                response_mime_type="application/json",
                response_schema=REPLY_SCHEMA,
                # A short judgement, not a long deliberation: no "thinking" tokens are paid for.
                thinking_config=types.ThinkingConfig(thinking_budget=0),
                http_options=types.HttpOptions(timeout=TIMEOUT_MS),
            ),
        )
        usage = response.usage_metadata
        return parse_reply(response.text or "",
                           usage.prompt_token_count if usage else None,
                           usage.candidates_token_count if usage else None)

    def chat(self, system: str, turns: list[tuple[str, str]]) -> str:
        """The next reply in a conversation of ("user" or "assistant", text) turns."""
        from google.genai import types

        response = self._client.models.generate_content(
            model=self.model,
            contents=[types.Content(role="user" if role == "user" else "model",
                                    parts=[types.Part.from_text(text=text)]) for role, text in turns],
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=0.2,
                max_output_tokens=400,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
                http_options=types.HttpOptions(timeout=TIMEOUT_MS),
            ),
        )
        if not (response.text or "").strip():
            raise ValueError("empty LLM reply")
        return response.text.strip()


class DailyLimit:
    """Allows at most `limit` calls per UTC day, per running instance of the app."""

    def __init__(self, limit: int):
        self.limit = limit
        self._day = ""
        self._count = 0
        self._lock = threading.Lock()

    def take(self) -> bool:
        """True and count one call if today's allowance is not used up."""
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        with self._lock:
            if today != self._day:
                self._day, self._count = today, 0
            if self._count >= self.limit:
                return False
            self._count += 1
            return True
