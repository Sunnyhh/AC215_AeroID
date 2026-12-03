"""Use random photos from the FGVC-Aircraft test split in the Play game, on this machine only.

The photos are licensed for non-commercial research, so they must not be published. They go
to data/play/, which is never committed or deployed; the local backend serves them from there
(see src/app/src/aeroid_app/play.py). Delete data/play/ to go back to the CC0 photos.

The sample is random and nothing is left out afterwards. AeroID's answers are recorded from
the site given. Needs the gcloud command, signed in to the team's project.

Run from src/frontend:
    python3 play-photos/sample_dataset.py https://aeroid-app-327757858675.us-central1.run.app 40
"""

import csv
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from record import ask, dataset_classes, recorded_answer

REPO = Path(__file__).resolve().parents[3]
OUT = REPO / "data" / "play"
BUCKET = "gs://ac215-aeroid-data/processed"


def copy(*paths: str, to: Path) -> None:
    subprocess.run(["gcloud", "storage", "cp", *paths, str(to)], check=True, capture_output=True,
                   env={**os.environ, "CLOUDSDK_STORAGE_SLICED_OBJECT_DOWNLOAD_THRESHOLD": "0"})


def wrong_choices(answer: dict, classes: list[dict]) -> list[str]:
    """Three other types: one from the same family if there is one, then the same maker."""
    others = [c for c in classes if c["variant"] != answer["variant"]]
    random.shuffle(others)
    family = [c for c in others if c["family"] == answer["family"]][:1]
    maker = [c for c in others if c["manufacturer"] == answer["manufacturer"] and c not in family][:1]
    rest = [c for c in others if c not in family + maker]
    return [c["label"] for c in (family + maker + rest)[:3]]


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("usage: python3 play-photos/sample_dataset.py <AeroID address> <number of photos>")
    site, count = sys.argv[1].rstrip("/"), int(sys.argv[2])
    catalog = subprocess.run(["curl", "-sS", "--fail", f"{site}/api/catalog"], capture_output=True, text=True, check=True)
    classes = [c for c in json.loads(catalog.stdout)["classes"] if c["in_model"]]
    types = dataset_classes(site)
    by_variant = {c["variant"]: c for c in classes}

    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        copy(f"{BUCKET}/manifest.csv", to=Path(tmp) / "manifest.csv")
        with open(Path(tmp) / "manifest.csv", newline="") as f:
            test = [row for row in csv.DictReader(f) if row["split"] == "test"]
        picked = random.sample(test, count)
        copy(*(f"{BUCKET}/fgvc-aircraft-2013b/data/images/{row['image_id']}.jpg" for row in picked), to=Path(tmp))
        for old in OUT.glob("*.jpg"):
            old.unlink()
        rounds = []
        for number, row in enumerate(picked, 1):
            photo = OUT / f"{number:02d}.jpg"
            photo.write_bytes((Path(tmp) / f"{row['image_id']}.jpg").read_bytes())
            answer = by_variant[row["variant"]]
            reply = ask(site, photo)
            rounds.append({
                "photo": photo.name, "variant": row["variant"], "answer": answer["label"],
                "others": wrong_choices(answer, classes), "license": "research use only",
                "source": "https://www.robots.ox.ac.uk/~vgg/data/fgvc-aircraft/",
                "aeroid": recorded_answer(reply, row["variant"], types),
            })
            print(f"{number:3} {row['variant']:14} {'right' if rounds[-1]['aeroid']['correct'] else 'wrong':6}"
                  f" photo alone: {rounds[-1]['aeroid']['photoGuess']}; final: {rounds[-1]['aeroid']['answer']}", flush=True)
    (OUT / "rounds.json").write_text(json.dumps({"rounds": rounds}, indent=2, ensure_ascii=False) + "\n")
    alone = sum(r["aeroid"]["photoGuess"] == r["answer"] for r in rounds)
    print(f"photo alone {alone}/{count}, final answer {sum(r['aeroid']['correct'] for r in rounds)}/{count}")


if __name__ == "__main__":
    main()
