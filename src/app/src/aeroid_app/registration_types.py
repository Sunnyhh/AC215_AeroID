"""Look up the aircraft type of a registration.

registration_types.json is generated from the OpenSky Network aircraft database by
scripts/build_registration_types.py; do not edit it by hand. It only knows aircraft that
are one of our types, and it is a snapshot: a newly delivered aircraft is missing, and a
few rows are wrong, so a person should always check the answer against the photo.

Data: The OpenSky Network, https://opensky-network.org
"""

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "registration_types.json"


@lru_cache(maxsize=1)
def _table() -> dict[str, tuple[str, ...]]:
    table = {}
    for key, registrations in json.loads(DATA.read_text())["types"].items():
        types = tuple(key.split("|"))
        for registration in registrations.split():
            table[registration] = types
    return table


def lookup(registration: str) -> list[str]:
    """Types for a registration in its stored form (see registration.normalize).

    []          not in the database
    [one]       the database is sure
    [several]   it is one of these; the database cannot say which (777-200 or 777-200ER)
    """
    return list(_table().get(registration, ()))
