"""Record AeroID's own answers for the photos in the Play game ("Beat the model").

The game shows fixed photos, so AeroID's answer to each is recorded once instead of being
asked for in every game. That keeps the game instant, lets it work without model weights,
and does not use up the site's daily LLM limit. Run it again after a new model is deployed.

src/data/playRounds.json lists the rounds. For each one this script sends the photo to a
running AeroID and rewrites the round's "aeroid" entry. Nothing else in the file changes.

Run from src/frontend (curl and Python only, no packages needed):
    python3 play-photos/record.py https://aeroid-app-327757858675.us-central1.run.app
To add a photo: put a JPEG you may publish in public/play-photos/, add a round with its answer,
options and source, then run this script.
"""

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUNDS = ROOT / "src" / "data" / "playRounds.json"


def dataset_classes(site: str) -> dict[str, str | None]:
    """Each aircraft type the app can name -> the dataset class it belongs to. The game's
    choices are dataset classes, so a 767-300ER counts as a 767-300 and an MD-82 as an MD-80."""
    reply = subprocess.run(["curl", "-sS", "--fail", f"{site}/api/catalog"], capture_output=True, text=True, check=True)
    return {c["variant"]: c["fgvc_variant"] for c in json.loads(reply.stdout)["classes"]}


def ask(site: str, photo: Path) -> dict:
    reply = subprocess.run(
        ["curl", "-sS", "--fail", "--max-time", "90", "-F", f"file=@{photo};type=image/jpeg",
         f"{site}/api/predict"],
        capture_output=True, text=True, check=True,
    )
    return json.loads(reply.stdout)


def recorded_answer(reply: dict, variant: str, classes: dict[str, str | None]) -> dict:
    """The parts of AeroID's reply that the game shows."""
    final, vit = reply["final"], reply["vit"]
    return {
        "answer": final["aircraft_type"],
        "correct": final["answer_kind"] == "variant" and classes.get(final["variant"]) == variant,
        "photoGuess": vit["label"],
        "photoConfidence": vit["confidence"],
        "registration": reply["ocr"]["registration"],
        "registryType": reply["registry"]["aircraft_type"],
    }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python3 play-photos/record.py <AeroID address>")
    site = sys.argv[1].rstrip("/")
    data = json.loads(ROUNDS.read_text())
    classes = dataset_classes(site)
    for item in data["rounds"]:
        reply = ask(site, ROOT / "public" / "play-photos" / item["photo"])
        if reply["is_stub"]:
            sys.exit("This AeroID is running without model weights, so its answers are not real.")
        item["aeroid"] = recorded_answer(reply, item["variant"], classes)
        data["model"] = reply["pipeline"]["model"]
        print(f"{item['variant']:12} {'right' if item['aeroid']['correct'] else 'wrong':6} {item['aeroid']['answer']}")
    data["recorded"] = date.today().isoformat()
    ROUNDS.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
