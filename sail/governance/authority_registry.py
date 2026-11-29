"""Authority registry — SAIL is the single governance authority.

There is exactly one authoritative governance decision source: SAIL.
This registry records that fact and the principals it governs. It
never creates a second authority, and no other system may register
itself here as a governance authority.
"""
from __future__ import annotations

from ..identity.principals import list_principals

AUTHORITY_ID = "sail"
AUTHORITY_NAME = "SAIL — Sovereign Autonomous Infrastructure Layer"


def get_authority() -> dict:
    return {
        "authority_id": AUTHORITY_ID,
        "authority_name": AUTHORITY_NAME,
        "single_authority": True,
        "principals": [p.model_dump() for p in list_principals()],
    }
