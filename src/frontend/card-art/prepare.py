"""Turn the raw aircraft sketches into the card artwork the app ships.

The sketches in raw/ were drawn by Gemini (white lines on black, left-side profile) and
saved under airline type codes (359 = A350-900). For each one this script:

  1. makes the background pure black and the lines pure white (removes JPEG haze);
  2. crops to the drawing, thickens the lines a little (cards show the sketch small),
     and places it in a 1280 x 560 frame with the same margins, so every aircraft sits
     the same way on its card;
  3. saves it as src/assets/cards/<card id>.webp.

Run from src/frontend:   uv run --no-project --with pillow --with numpy python card-art/prepare.py
To add a sketch: put the file in raw/, add a line to SKETCHES, run the script, and add the
card to src/data/cards.ts.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).parent
OUT = HERE.parent / "src" / "assets" / "cards"
FRAME = (1280, 560)  # wide and low, like the aircraft: less empty space above and below
FILL = 0.94          # the drawing's width as a share of the frame
THICKEN = 3          # the lines are widened by this many pixels, so they survive being shown small
BLACK, WHITE = 45, 190   # grey levels mapped to pure black and pure white

# raw file (without extension) -> card id (the id used in src/data/cards.ts)
SKETCHES = {
    "bcs3": "A220-300", "319": "A319", "320": "A320", "32n": "A320neo",
    "332": "A330-200", "33n": "A330-900", "343": "A340-300",
    "359": "A350-900", "35k": "A350-1000", "380": "A380",
    "737": "737-800", "7m8": "737-MAX-8", "744": "747-400", "748": "747-8",
    "757": "757-200", "763": "767-300", "772": "777-200",
}


def prepare(source: Path) -> Image.Image:
    grey = np.asarray(Image.open(source).convert("L"), dtype=np.float32)
    clean = np.clip((grey - BLACK) / (WHITE - BLACK), 0.0, 1.0)   # stretch: haze -> black, lines -> white
    rows, cols = np.where(clean > 0.5)
    box = (cols.min(), rows.min(), cols.max() + 1, rows.max() + 1)
    drawing = Image.fromarray((clean * 255).astype(np.uint8)).crop(box)
    scale = min(FRAME[0] * FILL / drawing.width, FRAME[1] * FILL / drawing.height)
    drawing = drawing.resize((round(drawing.width * scale), round(drawing.height * scale)), Image.LANCZOS)
    drawing = drawing.filter(ImageFilter.MaxFilter(THICKEN))
    frame = Image.new("L", FRAME, 0)
    frame.paste(drawing, ((FRAME[0] - drawing.width) // 2, (FRAME[1] - drawing.height) // 2))
    return frame


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for raw_name, card_id in SKETCHES.items():
        matches = sorted(HERE.glob(f"raw/{raw_name}.*"))
        if not matches:
            print(f"missing raw sketch for {card_id}: raw/{raw_name}.*")
            continue
        target = OUT / f"{card_id}.webp"
        prepare(matches[0]).save(target, "WEBP", lossless=True, method=6)
        print(f"{matches[0].name:12s} -> {target.name:16s} {target.stat().st_size / 1024:5.0f} KB")


if __name__ == "__main__":
    main()
