"""The aircraft types a contributor can choose from.

taxonomy.json  the 100 FGVC-Aircraft variants with their family and manufacturer,
               in the order of FGVC's variants.txt. Generated from the dataset's
               label files; do not edit by hand.
aliases.json   other names people use for a variant (ICAO codes such as B738,
               common spellings). Edit freely: aliases only help the search box
               find a variant. What is stored is always the FGVC name.

OTHER is the one extra choice, for aircraft outside the 100 classes.
"""

import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
OTHER = "other"


def display_name(variant: str, manufacturer: str) -> str:
    """"737-800" + "Boeing" -> "Boeing 737-800"; "Boeing 717" stays as it is."""
    return variant if variant.startswith(manufacturer) else f"{manufacturer} {variant}"


@lru_cache(maxsize=1)
def load_classes() -> list[dict]:
    """One entry per variant: variant, label (shown to people), family, manufacturer, aliases."""
    aliases = json.loads((HERE / "aliases.json").read_text())
    rows = json.loads((HERE / "taxonomy.json").read_text())
    unknown = set(aliases) - {row["variant"] for row in rows}
    if unknown:
        raise ValueError(f"aliases.json names variants that are not in taxonomy.json: {sorted(unknown)}")
    return [{**row, "label": display_name(row["variant"], row["manufacturer"]),
             "aliases": aliases.get(row["variant"], [])} for row in rows]


@lru_cache(maxsize=1)
def variants() -> frozenset[str]:
    return frozenset(row["variant"] for row in load_classes())
