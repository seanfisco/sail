"""Amendment control — the only path to a constitutional change.

Rules enforced here, deterministically:
1. The proposer must be a human principal. An agent proposing an
   amendment to its own governing authority is self-amendment and is
   rejected (LAW 000).
2. Immutable laws (LAW 000, LAW 001) cannot be amended at all.
3. A human approval reference is required; an agent-generated
   approval is not human approval.
4. A proposal is recorded as a proposal only. It never applies itself.
   Applying a proposal requires a separate human approval, recorded
   in the audit log. In Genesis, no proposal is applied automatically.

All outcomes are audited by the caller through the store's audit log.
"""
from __future__ import annotations

from .immutable_rules import is_immutable, law_exists


def propose_amendment(principal: dict, law_id: str, proposed_text: str,
                      human_approval_reference: str | None) -> dict:
    """Return a proposal record with status PROPOSED or DENIED."""
    if principal.get("principal_type") != "human":
        return {"status": "DENIED", "reason": "SELF_AMENDMENT_REJECTED",
                "law_id": law_id,
                "detail": "Only a human principal may propose a constitutional amendment."}
    if not law_exists(law_id):
        return {"status": "DENIED", "reason": "UNKNOWN_LAW", "law_id": law_id,
                "detail": f"No such law: {law_id}."}
    if is_immutable(law_id):
        return {"status": "DENIED", "reason": "IMMUTABLE_LAW",
                "law_id": law_id,
                "detail": f"{law_id} is immutable and cannot be amended."}
    if not human_approval_reference:
        return {"status": "DENIED", "reason": "MISSING_HUMAN_APPROVAL",
                "law_id": law_id,
                "detail": "A constitutional amendment requires an explicit human approval reference."}
    if not proposed_text or not proposed_text.strip():
        return {"status": "DENIED", "reason": "EMPTY_PROPOSAL", "law_id": law_id,
                "detail": "Proposed text must not be empty."}
    return {"status": "PROPOSED", "reason": "OK", "law_id": law_id,
            "proposed_text": proposed_text.strip(),
            "proposer_id": principal["principal_id"],
            "human_approval_reference": human_approval_reference,
            "detail": "Proposal recorded. It does not apply itself; application requires separate human approval."}
