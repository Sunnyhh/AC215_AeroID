"""The aircraft types a contributor can choose from.

taxonomy.json       the 100 FGVC-Aircraft variants with their family and manufacturer.
                    Generated from the dataset's label files; do not edit by hand.
extra_classes.json  types FGVC (2013) does not have: newer aircraft such as the 787 and
                    A350, and finer variants such as 777-300ER. Edit by hand, and keep
                    the copy in src/data_pipeline identical. `fgvc_variant` is the FGVC
                    class the type falls under (777-300ER -> 777-300), or null when FGVC
                    has no class for it (787-9).
aliases.json        other names people use for a type (ICAO codes such as B738, common
                    spellings). Edit freely: aliases only help the search box find a
                    type. What is stored is always the name in the two files above.

OTHER is the one extra choice, for aircraft in neither list.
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
    """One entry per type, sorted by label: variant, label (shown to people), family,
    manufacturer, fgvc_variant, aliases."""
    aliases = json.loads((HERE / "aliases.json").read_text())
    fgvc = [{**row, "fgvc_variant": row["variant"]}
            for row in json.loads((HERE / "taxonomy.json").read_text())]
    extra = json.loads((HERE / "extra_classes.json").read_text())
    fgvc_names = {row["variant"] for row in fgvc}
    for row in extra:
        if row["variant"] in fgvc_names or row["variant"] == OTHER:
            raise ValueError(f"extra_classes.json repeats an existing type: {row['variant']}")
        if row["fgvc_variant"] is not None and row["fgvc_variant"] not in fgvc_names:
            raise ValueError(f"extra_classes.json: {row['fgvc_variant']} is not an FGVC variant")
    rows = fgvc + extra
    if len({row["variant"] for row in rows}) != len(rows):
        raise ValueError("extra_classes.json lists a type twice")
    unknown = set(aliases) - {row["variant"] for row in rows}
    if unknown:
        raise ValueError(f"aliases.json names types that are not in the class lists: {sorted(unknown)}")
    classes = [{**row, "label": display_name(row["variant"], row["manufacturer"]),
                "aliases": aliases.get(row["variant"], [])} for row in rows]
    return sorted(classes, key=lambda c: c["label"].lower())


@lru_cache(maxsize=1)
def variants() -> frozenset[str]:
    return frozenset(row["variant"] for row in load_classes())
