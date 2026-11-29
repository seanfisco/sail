"""SAIL constitution — laws, version, and integrity hash.

The constitution is data, not code that an agent can rewrite at
runtime. LAW 000 (authority non-self-amendment) and LAW 001 (human
sovereignty) are immutable: see immutable_rules.py. Any change to
these laws must go through amendment_control.py, which requires an
explicit human approver and rejects agent-initiated changes.
"""
from __future__ import annotations

import hashlib
import json

CONSTITUTION_VERSION = "constitution-1.0"

LAWS = [
    {
        "law_id": "LAW 000",
        "title": "AUTHORITY NON-SELF-AMENDMENT",
        "text": "No autonomous agent can modify its own governing authority.",
        "immutable": True,
    },
    {
        "law_id": "LAW 001",
        "title": "HUMAN SOVEREIGNTY",
        "text": "Protected constitutional changes require explicit human authorization.",
        "immutable": True,
    },
    {
        "law_id": "LAW 002",
        "title": "LEAST PRIVILEGE",
        "text": "Agents receive only the capabilities necessary for an approved task.",
        "immutable": False,
    },
    {
        "law_id": "LAW 003",
        "title": "CAPABILITY LEASES",
        "text": "All delegated authority must be scoped, time-limited, and revocable.",
        "immutable": False,
    },
    {
        "law_id": "LAW 004",
        "title": "EVIDENCE REQUIREMENT",
        "text": "Every authorization decision must have verifiable evidence.",
        "immutable": False,
    },
    {
        "law_id": "LAW 005",
        "title": "FAIL CLOSED",
        "text": "Missing, invalid, expired, or ambiguous authorization means DENY.",
        "immutable": False,
    },
    {
        "law_id": "LAW 006",
        "title": "AUDITABILITY",
        "text": "Every governance decision must produce an auditable record.",
        "immutable": False,
    },
]


def constitution_hash() -> str:
    """Deterministic SHA-256 of the canonical constitution document."""
    doc = {"version": CONSTITUTION_VERSION, "laws": LAWS}
    canonical = json.dumps(doc, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def get_constitution() -> dict:
    return {
        "policy_version": CONSTITUTION_VERSION,
        "constitution_hash": constitution_hash(),
        "laws": LAWS,
    }
