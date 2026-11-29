"""Evidence verification — deterministic, fail-closed.

A request's evidence is valid only when:
- at least one evidence reference is present (when the policy
  requires evidence), and
- if a proof_reference is supplied, it recomputes against the
  canonical request fingerprint.

Integration 1 (v1.1.0): evidence references may cite Synapse Ledger
events, format "synapse:<event_id>". A cited Synapse event is
verified by fetching it from Synapse and recomputing its content
hash (see sail/ledger/synapse_adapter.py). The verifier is injected
so this module stays free of network code:
  synapse_verifier(reference) -> {"status": VERIFIED|INVALID|UNKNOWN,
                                  "event_id": ..., "reason": ...}
- A cited event whose hash does not recompute is INVALID evidence.
- A cited event that cannot be resolved (absent, or Synapse
  unreachable) is UNKNOWN evidence. UNKNOWN evidence can never
  support an APPROVED decision that depends on it; the decision
  engine denies with EVIDENCE_UNKNOWN when the policy requires
  evidence, and otherwise records verification_status UNKNOWN.
- Without a verifier (no Synapse configured), a synapse: reference
  is UNKNOWN: SAIL cannot verify what it cannot fetch.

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
                    fingerprint: dict,
                    synapse_verifier=None) -> dict:
    """Return {"valid", "reason", "synapse_unknown", "synapse_invalid",
    "synapse_status"}.

    "valid" covers the pre-Integration-1 checks only (references
    present, proof recomputes). The synapse_* fields report the
    Synapse-evidence check separately so the engine can apply the
    fail-closed rules without conflating the two.
    """
    result = {"valid": True, "reason": "OK", "synapse_unknown": False,
              "synapse_invalid": False, "synapse_status": {}}
    if not evidence_references:
        result.update({"valid": False, "reason": "MISSING_EVIDENCE"})
        return result
    if proof_reference is not None:
        if not verify_proof(fingerprint, proof_reference):
            result.update({"valid": False, "reason": "INVALID_SIGNATURE"})
            return result
    for ref in evidence_references:
        if not isinstance(ref, str) or not ref.startswith("synapse:"):
            continue
        if synapse_verifier is None:
            result["synapse_status"][ref] = {
                "status": "UNKNOWN", "reason": "SYNAPSE_NOT_CONFIGURED"}
            result["synapse_unknown"] = True
            continue
        checked = synapse_verifier(ref)
        result["synapse_status"][ref] = checked
        if checked["status"] == "INVALID":
            result["synapse_invalid"] = True
        elif checked["status"] == "UNKNOWN":
            result["synapse_unknown"] = True
    return result
