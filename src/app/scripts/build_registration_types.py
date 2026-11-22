"""Build registration_types.json: registration -> aircraft type, from the OpenSky aircraft database.

The contribute page uses the file to fill in the aircraft type once a registration is typed.

    1. Download a complete monthly snapshot (about 100 MB, not kept in the repo) from
       https://opensky-network.org/datasets/metadata/
       for example aircraft-database-complete-2025-08.csv
    2. cd src/app && uv run python scripts/build_registration_types.py <path to that csv>

How a row becomes a type:
  * The row's ICAO type code (B77W, A359) is looked up in a table built from aliases.json,
    so a code added there is picked up here on the next run.
  * Most codes mean exactly one of our types. A few cover several (B772 is both 777-200 and
    777-200ER). For those the model text decides when it says so ("777-212ER", "747-87UF");
    when it does not, every possible type is kept and the page asks the contributor to pick.
  * Aircraft whose code is not one of our types are left out.

Data: The OpenSky Network, https://opensky-network.org (aircraft database, provided as is).
"""

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from aeroid_app import taxonomy
from aeroid_app.registration import normalize

OUT = Path(taxonomy.__file__).parent / "registration_types.json"
CODE = re.compile(r"[A-Z0-9]{2,4}")

# Codes that aliases.json cannot give, because the alias would be wrong in the search box.
MORE_CODES = {
    "E45X": ["ERJ 145"], "DC94": ["DC-9-40"], "CONC": ["Concorde"],
    "E135": ["ERJ 140"],   # ICAO has one code for the ERJ 135 and 140
    "DC3": ["C-47"],       # and one for the DC-3 and its military version
    # Freighters share the passenger aircraft's code.
    "B733": ["737-300F"], "B734": ["737-400F"], "B738": ["737-800F"], "B744": ["747-400F"],
    "B752": ["757-200F"], "B762": ["767-200F"], "B763": ["767-300F"], "A321": ["A321F"],
    "A333": ["A330-300F"],
}

# Signs of a freighter in the model text: 747-87UF, 767-316F(ER), A330-243F, 737-8AS(BCF),
# 757-24APF, A300F4-605R, 777-FS2, MD-11F. A customer code such as 737-8F2 is not one.
FREIGHTER = re.compile(
    r"\d[A-Z0-9]{2}\(?F(?![A-Z0-9])|\d\(?(ER)?F(?![A-Z0-9])|\(F\)|BCF|BDSF|PCF|P2F|SCD|ERF"
    r"|[0-9A-Z(]SF(?![A-Z0-9])|[0-9A-Z(]PF(?![A-Z0-9])|FREIGHTER|CARGO|777-?F|A300F|-11C?F")
# Freighters converted from passenger aircraft are few next to the passenger fleet, so with
# no sign of a freighter these codes mean the passenger type.
PASSENGER_UNLESS_FREIGHTER = {"B733": "737-300", "B734": "737-400", "B738": "737-800",
                              "B752": "757-200", "A321": "A321", "A333": "A330-300"}
# Airbus writes the F into the designation of a factory freighter (A330-243F), so a model
# text without it is the passenger type.
PASSENGER_IF_MODEL_GIVEN = {"A332": "A330-200", "A306": "A300-600"}


def code_table() -> dict[str, list[str]]:
    """ICAO type code -> our types that use it."""
    table: dict[str, list[str]] = {}
    for row in taxonomy.load_classes():
        for name in [row["variant"], *row["aliases"]]:
            code = re.sub(r"[- ]", "", name).upper()
            if CODE.fullmatch(code) and row["variant"] not in table.setdefault(code, []):
                table[code].append(row["variant"])
    for code, variants in MORE_CODES.items():
        for variant in variants:
            if variant not in taxonomy.variants():
                raise ValueError(f"{variant} is not one of our types")
            if variant not in table.setdefault(code, []):
                table[code].append(variant)
    return table


def decide(code: str, model: str, candidates: list[str]) -> list[str]:
    """Narrow a code's types with the model text. One type back means we are sure."""
    if len(candidates) == 1:
        return candidates
    text = re.sub(r"BOEING|AIRBUS|EMBRAER|DOUGLAS", "", model.upper()).strip()
    freighter = [c for c in candidates if c.endswith("F")]
    if freighter and FREIGHTER.search(text):
        return freighter
    if code in PASSENGER_UNLESS_FREIGHTER:
        return [PASSENGER_UNLESS_FREIGHTER[code]]
    if code in PASSENGER_IF_MODEL_GIVEN and text:
        return [PASSENGER_IF_MODEL_GIVEN[code]]
    if code == "B77L" and "LR" in text:
        return ["777-200LR"]
    if code == "B748" and re.search(r"8I|BBJ|INTERCONTINENTAL", text):
        return ["747-8I"]
    if code in ("B739", "B762", "B763", "B772") and "ER" in text:
        return [c for c in candidates if c.endswith("ER")]
    if code == "E135" and text:
        return ["ERJ 140"] if re.search(r"140|135KL", text) else ["ERJ 135"]
    if code == "DC3":
        if re.search(r"C-?47|C-?53|R4D|DAKOTA|SKYTRAIN", text):
            return ["C-47"]
        if re.search(r"DC-?3", text):
            return ["DC-3"]
    return candidates


def build(csv_path: Path) -> dict[str, list[str]]:
    table = code_table()
    found: dict[str, set[tuple[str, ...]]] = {}
    with open(csv_path, encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle, quotechar="'"):
            candidates = table.get(row["typecode"].strip().upper())
            if not candidates or not row["registration"].strip():
                continue
            try:
                registration, _ = normalize(row["registration"])
            except ValueError:
                continue
            found.setdefault(registration, set()).add(
                tuple(decide(row["typecode"].strip().upper(), row["model"], candidates)))
    result = {}
    for registration, answers in found.items():
        # A registration listed twice with different types (reused, or a wrong row):
        # keep every type, so the contributor decides. Too many means the rows are noise.
        types = sorted({t for answer in answers for t in answer})
        if len(types) <= 4:
            result[registration] = types
    return result


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1])
    result = build(source)
    grouped: dict[str, list[str]] = {}
    for registration, types in result.items():
        grouped.setdefault("|".join(types), []).append(registration)
    data = {
        "source": f"The OpenSky Network aircraft database, {source.name}, https://opensky-network.org",
        # "A|B": the registration is one of these types, the database cannot say which.
        "types": {key: " ".join(sorted(regs)) for key, regs in sorted(grouped.items())},
    }
    OUT.write_text(json.dumps(data, indent=1) + "\n")
    sure = sum(1 for types in result.values() if len(types) == 1)
    print(f"{len(result)} registrations, {sure} with one type, {len(result) - sure} with several")
    print(f"wrote {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")
    for key, n in Counter("|".join(t) for t in result.values() if len(t) > 1).most_common(12):
        print(f"  {n:6d}  {key}")


if __name__ == "__main__":
    main()
