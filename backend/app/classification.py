"""CPC/IPC classification code normalisation (spec 034).

Normalises LLM-returned classification codes to the canonical format
defined by the EPO Guide to the CPC and WIPO IPC search documentation:
    Section + Class + Subclass + space + Group + / + Subgroup
    e.g. "C07D 203/02"

The WIPO search accepts "A61M16", "A61M 16", and "A61M-16/00" as
equivalent, but the canonical form has:
- Uppercase letters
- A space between subclass (letter) and group (digits)
- No spaces around the slash
- No hyphens
"""
from __future__ import annotations

import re


def normalise_classification_code(raw: str) -> str:
    """Normalise a CPC/IPC code to canonical format.

    Examples:
        "c07d-203/02"    -> "C07D 203/02"
        "C07D203/02"     -> "C07D 203/02"
        "c07d 203 / 02"  -> "C07D 203/02"
        "A61M16/00"      -> "A61M 16/00"
        "H04W 72/0453"   -> "H04W 72/0453"

    Raises ValueError if the code doesn't match the expected pattern.
    """
    if not raw or not raw.strip():
        raise ValueError("empty classification code")

    code = raw.strip().upper()

    # Remove hyphens (C07D-203/02 -> C07D203/02)
    code = code.replace("-", "")

    # Remove all spaces
    code = code.replace(" ", "")

    # Insert space between subclass (letter) and group (digits) if missing.
    # Pattern: section letter + 2-digit class + subclass letter + digits
    # e.g. C07D203 -> C07D 203
    code = re.sub(r"^([A-H]\d{2}[A-Z])(\d)", r"\1 \2", code)

    # Normalise the slash: ensure no spaces around it
    code = code.replace(" / ", "/").replace(" /", "/").replace("/ ", "/")

    # Validate the final format: LETTER + 2 digits + LETTER + space + digits + / + digits
    if not re.match(r"^[A-H]\d{2}[A-Z] \d{1,3}/\d{2,6}$", code):
        raise ValueError(f"invalid classification code format: {raw!r} -> {code!r}")

    return code
