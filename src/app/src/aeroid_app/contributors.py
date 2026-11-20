"""Who may upload to the contribute portal, and under which name.

There is one shared passcode for the whole group and a fixed list of contributor
names. A contributor enters the passcode and picks their name from the list; nobody
types a name, so one person is always recorded under exactly one spelling.

This suits a small group that trusts each other: the passcode keeps strangers out,
but anyone who knows it could pick another person's name.

Both live in the field store as contributors.json (next to uploads/, never in git):

  {"names": ["allen", "sunny"],
   "passcode": {"salt": "<hex>", "hash": "<hex>"}}

The passcode itself is not stored, only a salted scrypt hash, and it cannot be read
back: set a new one if it is forgotten.

Manage it from the command line (it follows AEROID_FIELD_URI, so the same commands
work for the local folder and for the bucket):

  aeroid-contributors passcode             set a new random passcode and print it once
  aeroid-contributors passcode --choose    type your own passcode instead
  aeroid-contributors add "Sunny Li"       put a name on the list
  aeroid-contributors add "Allen Xu" "Jeff Dai"   or several at once
  aeroid-contributors remove sunny
  aeroid-contributors list
"""

import argparse
import getpass
import hashlib
import hmac
import json
import re
import secrets
import time

from aeroid_app.storage import field_root, get_store

FILE = "contributors.json"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,39}")
MIN_PASSCODE = 8
CACHE_SECONDS = 60  # how long a server keeps the file before reading it again
_cache: dict[str, tuple[float, dict]] = {}
# (stored hash, SHA-256 of a passcode that matched it). scrypt is slow on purpose;
# remembering a match keeps a 300-photo batch from paying that cost 300 times.
_verified: set[tuple[str, str]] = set()


def clear_cache() -> None:
    _cache.clear()
    _verified.clear()


def load(fresh: bool = False) -> dict:
    """{"names": [...], "passcode": {...} or None}, cached briefly."""
    key = field_root()
    cached = _cache.get(key)
    if cached and not fresh and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    raw = get_store().backend.read(FILE)
    data = json.loads(raw) if raw else {}
    settings = {"names": list(data.get("names", [])), "passcode": data.get("passcode")}
    clear_cache()
    _cache[key] = (time.monotonic(), settings)
    return settings


def save(settings: dict) -> None:
    settings = {"names": sorted(settings["names"], key=str.lower), "passcode": settings["passcode"]}
    get_store().backend.write(FILE, (json.dumps(settings, indent=2) + "\n").encode(), "application/json")
    clear_cache()


def _scrypt(passcode: str, salt: bytes) -> str:
    return hashlib.scrypt(passcode.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def passcode_ok(given: str | None) -> bool:
    """True when `given` is the shared passcode. False when none has been set."""
    stored = load()["passcode"]
    if not stored or not given:
        return False
    fingerprint = (stored["hash"], hashlib.sha256(given.encode()).hexdigest())
    if fingerprint in _verified:
        return True
    if hmac.compare_digest(_scrypt(given, bytes.fromhex(stored["salt"])), stored["hash"]):
        _verified.add(fingerprint)
        return True
    return False


def names() -> list[str]:
    return list(load()["names"])


def set_passcode(passcode: str | None = None) -> str:
    """Store a new shared passcode (a random one unless given) and return it."""
    if passcode is None:
        passcode = secrets.token_urlsafe(9)
    if len(passcode) < MIN_PASSCODE or passcode != passcode.strip():
        raise ValueError(f"A passcode is at least {MIN_PASSCODE} characters, with no space at either end.")
    settings = load(fresh=True)
    salt = secrets.token_bytes(16)
    settings["passcode"] = {"salt": salt.hex(), "hash": _scrypt(passcode, salt)}
    save(settings)
    return passcode


def add(name: str) -> str:
    """Put a name on the list and return it as stored."""
    name = name.strip()
    if not NAME.fullmatch(name):
        raise ValueError("A name is 1-40 letters, digits, spaces, dots, hyphens or underscores.")
    settings = load(fresh=True)
    twin = next((existing for existing in settings["names"] if existing.lower() == name.lower()), None)
    if twin:
        raise ValueError(f"{twin!r} is already on the list.")
    settings["names"].append(name)
    save(settings)
    return name


def remove(name: str) -> None:
    settings = load(fresh=True)
    if name not in settings["names"]:
        raise ValueError(f"No contributor named {name!r}.")
    settings["names"].remove(name)
    save(settings)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="aeroid-contributors",
                                     description="Manage who may upload to the contribute portal.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_pass = sub.add_parser("passcode", help="Set the shared passcode (replaces the current one)")
    p_pass.add_argument("--choose", action="store_true",
                        help="Type your own passcode instead of getting a random one")
    p_add = sub.add_parser("add", help="Put one or more contributor names on the list")
    p_add.add_argument("names", nargs="+", metavar="name",
                       help="Quote a name that contains a space")
    p_remove = sub.add_parser("remove", help="Take a contributor name off the list")
    p_remove.add_argument("name")
    sub.add_parser("list", help="Show contributor names and whether a passcode is set")
    args = parser.parse_args(argv)
    try:
        if args.command == "passcode":
            if args.choose:
                chosen = getpass.getpass("New shared passcode: ")
                if chosen != getpass.getpass("Type it again: "):
                    raise ValueError("The two entries differ. Nothing was changed.")
                set_passcode(chosen)
                print("Shared passcode set. The previous one no longer works.")
            else:
                print(f"Shared passcode: {set_passcode()}")
                print("Pass it on privately. It is not stored and cannot be shown again.")
        elif args.command == "add":
            # Every name is tried, so one duplicate does not block the rest.
            problems = []
            for name in args.names:
                try:
                    print(f"Added {add(name)}.")
                except ValueError as error:
                    problems.append(f"{name}: {error}")
            if problems:
                raise ValueError("\n".join(problems))
        elif args.command == "remove":
            remove(args.name)
            print(f"Removed {args.name}.")
        else:
            settings = load(fresh=True)
            print("Passcode: " + ("set" if settings["passcode"] else "not set (run: passcode)"))
            print("\n".join(settings["names"]) if settings["names"]
                  else "No contributors yet (run: add NAME)")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
