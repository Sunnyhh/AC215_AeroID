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
import re
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).parent
OTHER = "other"
_NON_ALNUM = re.compile(r"[^a-z0-9]")
_AIRBUS_SUBCODE = re.compile(r"^a?(3[0-9]{2})([0-9])[0-9a-z]{2}$")
_BOEING_SUBCODE = re.compile(r"^b?(7[0-9]7)([0-9])[0-9a-z]{2}$")


def display_name(variant: str, manufacturer: str) -> str:
    """"737-800" + "Boeing" -> "Boeing 737-800"; "Boeing 717" stays as it is."""
    return variant if variant.startswith(manufacturer) else f"{manufacturer} {variant}"


def family_display_name(family: str, manufacturer: str) -> str:
    """"A320" + "Airbus" -> "Airbus A320"; "Boeing 737" + "Boeing" -> "Boeing 737"."""
    if manufacturer == "unknown" or family.startswith(manufacturer):
        return family
    return f"{manufacturer} {family}"


def normalize_key(text: str) -> str:
    return _NON_ALNUM.sub("", (text or "").lower())


def expand_subcodes(normalized: str) -> list[str]:
    """Strip Boeing/Airbus engine and customer subcodes to their base variant key.

    Examples:
      a330343 -> a330300
      7378as  -> 737800
      a320214 -> a320
    """
    candidates = [normalized]
    m_airbus = _AIRBUS_SUBCODE.match(normalized)
    if m_airbus:
        family, series = m_airbus.group(1), m_airbus.group(2)
        candidates.append(f"a{family}" if family in {"318", "319", "320", "321"} else f"a{family}{series}00")
    m_boeing = _BOEING_SUBCODE.match(normalized)
    if m_boeing:
        family, series = m_boeing.group(1), m_boeing.group(2)
        candidates.append(f"{family}{series}00")
    return candidates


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


@lru_cache(maxsize=1)
def _lookup_index() -> dict[str, dict]:
    """Normalized key -> taxonomy entry (exact variants, labels, and aliases)."""
    index: dict[str, dict] = {}
    for entry in load_classes():
        for raw in (entry["variant"], entry["label"], *entry["aliases"]):
            key = normalize_key(raw)
            if key and key not in index:
                index[key] = entry
    return index


def resolve_aircraft_type(raw_type: str) -> dict | None:
    """Map a free-text registry aircraft type (e.g. 'Airbus A320-214', 'Boeing 737-8AS',
    'B738', '787-9') onto an AeroID taxonomy entry, or None when unmapped."""
    if not raw_type or not raw_type.strip():
        return None
    index = _lookup_index()
    full_key = normalize_key(raw_type)
    candidates = list(expand_subcodes(full_key))

    # Also test without a leading manufacturer prefix (e.g. "Boeing 737-8AS" -> "7378as").
    parts = raw_type.strip().split(None, 1)
    if len(parts) == 2:
        tail_key = normalize_key(parts[1])
        candidates.extend(expand_subcodes(tail_key))

    for key in candidates:
        if key in index:
            return index[key]
    return None
