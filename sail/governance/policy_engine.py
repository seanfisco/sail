"""Policy engine — deterministic policy loading.

Policies are versioned with the constitution. The current policy
version is 'constitution-1.0'. A decision request that names a
different policy version is denied: the engine never evaluates under
a policy it does not hold. Policy changes are explicit version bumps,
recorded in the audit log; they never silently alter past decisions.
"""
from __future__ import annotations

from ..capabilities.capability import CAPABILITIES, Capability
from ..constitution.laws import CONSTITUTION_VERSION

CURRENT_POLICY_VERSION = CONSTITUTION_VERSION


def load_policy(capability: str) -> Capability | None:
    return CAPABILITIES.get(capability)


def policy_version_for(capability: str) -> str:
    return CURRENT_POLICY_VERSION


def check_policy_version(requested: str | None) -> dict:
    """A request naming no version uses the current version. A request
    naming a different version is denied — never silently re-evaluated."""
    if requested is None:
        return {"ok": True, "policy_version": CURRENT_POLICY_VERSION}
    if requested != CURRENT_POLICY_VERSION:
        return {"ok": False, "reason": "POLICY_VERSION_MISMATCH",
                "policy_version": requested}
    return {"ok": True, "policy_version": requested}
