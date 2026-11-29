"""Immutable rules — what can never be changed by an agent.

LAW 000 and LAW 001 are immutable. No amendment path, approval, or
policy version may alter them. Any attempt to do so is rejected and
audited. Mutable laws (LAW 002–006) may only be amended through
amendment_control.py with explicit human authorization.
"""
from __future__ import annotations

from .laws import LAWS

IMMUTABLE_LAW_IDS = frozenset(
    law["law_id"] for law in LAWS if law["immutable"]
)


def is_immutable(law_id: str) -> bool:
    return law_id in IMMUTABLE_LAW_IDS


def law_exists(law_id: str) -> bool:
    return any(law["law_id"] == law_id for law in LAWS)
