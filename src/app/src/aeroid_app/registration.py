"""Bring a typed aircraft registration to one stored form.

People type the same registration many ways: "g eupt", "GEUPT", "g-eupt". This
module turns all of them into "G-EUPT", so one airframe is never stored under two
spellings. Rules:

  * uppercase, no spaces or dots;
  * a hyphen after the country prefix, for countries that paint one (G-EUPT, D-AIBA);
  * no hyphen for countries that do not (United States N123AB, Japan JA8089, Korea HL7402).

A registration that fits no known national pattern is still accepted (military
serials, countries missing from the table), but reported as not recognised so the
page can ask the uploader to double-check it.
"""

import re

MAX_LENGTH = 10

# Countries that write the registration without a hyphen: prefix -> pattern of the rest.
NO_HYPHEN = {
    # United States: 1-5 characters after N, starting with a digit 1-9, at most two
    # trailing letters, never I or O.
    "N": re.compile(r"[1-9](\d{0,4}|\d{0,3}[A-HJ-NP-Z]|\d{0,2}[A-HJ-NP-Z]{2})"),
    "JA": re.compile(r"[0-9A-Z]{4}"),   # Japan
    "HL": re.compile(r"\d{4}"),         # South Korea
    "UK": re.compile(r"\d{5}"),         # Uzbekistan
}

# Countries that paint a hyphen after the prefix. Add a prefix here when a new one turns up.
HYPHEN_PREFIXES = {
    # Europe
    "G", "D", "F", "I", "M", "EI", "EC", "CS", "OO", "PH", "OE", "HB", "SE", "OY", "LN", "OH",
    "TF", "SP", "OK", "OM", "HA", "YR", "LZ", "SX", "TC", "9H", "9A", "S5", "YL", "LY", "ES",
    "LX", "T7", "3A", "ZA", "Z3", "E7", "YU", "4O", "ER", "UR", "RA", "EW", "5B", "2",
    # Americas
    "C", "XA", "XB", "XC", "PP", "PR", "PS", "PT", "PU", "LV", "CC", "CP", "CX", "ZP", "OB",
    "HC", "HK", "HP", "TI", "TG", "YS", "HR", "YN", "YV", "CU", "HI", "6Y", "C6", "8P", "9Y",
    "P4", "PJ", "VP", "VQ", "V2",
    # Asia and Pacific
    "B", "VH", "ZK", "9V", "9M", "HS", "VT", "AP", "S2", "4R", "9N", "PK", "VN", "XU", "RP",
    "RDPL", "XY", "A5", "P2", "DQ", "UP", "EK", "EX", "EY", "EZ", "4K", "4L", "JU",
    # Middle East and Africa
    "A6", "A7", "A9C", "A4O", "HZ", "4X", "JY", "OD", "YI", "EP", "YK", "9K", "SU", "CN", "TS",
    "7T", "5A", "ET", "5Y", "5H", "5X", "9XR", "5N", "9G", "ZS", "V5", "A2", "D2", "C9",
    "3B", "TU", "6V", "TJ", "TR", "9Q", "ST", "7Q", "9J", "5R",
}
SUFFIX = re.compile(r"[0-9A-Z]{2,5}")
# One-character prefixes are checked more strictly, so that a military serial such as
# the Italian MM7286 is not mistaken for an Isle of Man registration.
STRICT_SUFFIX = {
    "G": re.compile(r"[A-Z]{4}"), "D": re.compile(r"[A-Z]{4}"), "F": re.compile(r"[A-Z]{4}"),
    "I": re.compile(r"[A-Z]{4}"), "M": re.compile(r"[A-Z]{4}"), "2": re.compile(r"[A-Z]{4}"),
    "C": re.compile(r"[FGI][A-Z]{3}"),      # Canada: C-Fxxx, C-Gxxx, C-Ixxx
    "B": re.compile(r"[0-9A-Z]{3,5}"),      # China, Hong Kong, Taiwan
}
# "+" appears in German military serials (30+68).
ALLOWED = re.compile(r"[0-9A-Z+-]+")
LONGEST_PREFIX = max(len(p) for p in HYPHEN_PREFIXES | set(NO_HYPHEN))


def normalize(raw: str) -> tuple[str, bool]:
    """Return (stored form, recognised). Raise ValueError when it cannot be a registration."""
    text = re.sub(r"[\s.]", "", raw or "").upper()
    if not text:
        raise ValueError("Enter a registration, or tick “Registration not visible”.")
    if not ALLOWED.fullmatch(text) or len(text) > MAX_LENGTH or not text.strip("-"):
        raise ValueError("A registration has only letters, digits and hyphens, at most "
                         f"{MAX_LENGTH} characters.")
    compact = text.replace("-", "")

    # The longest prefix wins, so CS-TUA is Portugal and not Canada's C-.
    for length in range(min(LONGEST_PREFIX, len(compact) - 1), 0, -1):
        prefix, rest = compact[:length], compact[length:]
        if prefix in NO_HYPHEN and NO_HYPHEN[prefix].fullmatch(rest):
            return compact, True
        if prefix in HYPHEN_PREFIXES and STRICT_SUFFIX.get(prefix, SUFFIX).fullmatch(rest):
            return f"{prefix}-{rest}", True
    # Unknown pattern: keep what was typed (hyphen included) and let the page warn.
    return text.strip("-"), False
