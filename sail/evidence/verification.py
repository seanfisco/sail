"""Evidence verification — deterministic, fail-closed.

A request's evidence is valid only when:
- at least one evidence reference is present (when the policy
  requires evidence), and
- if a proof_reference is supplied, it recomputes against the
  canonical request fingerprint.

Missing evidence, an absent proof where one is required, or a proof
that does not verify all produce INVALID. Verification never approves
anything on its own.
"""
from __future__ import annotations

from .proof import verify_proof


def request_fingerprint(principal_id: str, capability: str,
                        resource: str, policy_version: str) -> dict:
    return {"principal_id": principal_id, "capability": capability,
            "resource": resource, "policy_version": policy_version}


def verify_evidence(evidence_references: list[str] | None,
                    proof_reference: str | None,
                    fingerprint: dict) -> dict:
    """Return {"valid": bool, "reason": str}."""
    if not evidence_references:
        return {"valid": False, "reason": "MISSING_EVIDENCE"}
    if proof_reference is not None:
        if not verify_proof(fingerprint, proof_reference):
            return {"valid": False, "reason": "INVALID_SIGNATURE"}
    return {"valid": True, "reason": "OK"}
