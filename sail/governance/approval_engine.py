"""Approval engine — pending human approval queue.

Every approval must include: request identifier, requesting
principal, requested capability, resource scope, reason, policy
reference, evidence references, expiration, and the human approver
identity. An agent-generated approval is NOT human approval: approve()
rejects any approver whose principal_type is not 'human'.

Approving a request creates the approval record and issues a
capability lease for the approved scope, valid until the approval's
expiration. The lease's approval_reference is the approval id.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from ..capabilities.capability import get_capability


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ApprovalEngine:
    def __init__(self, store):
        self.store = store

    def create_request(self, principal_id: str, capability: str,
                       resource_scope: list[str], reason: str,
                       policy_reference: str, evidence_references: list[str],
                       expires_at: datetime) -> dict:
        approval_id = str(uuid.uuid4())
        approval = {
            "approval_id": approval_id,
            "principal_id": principal_id,
            "capability": capability,
            "resource_scope": list(resource_scope),
            "reason": reason,
            "policy_reference": policy_reference,
            "evidence_references": list(evidence_references),
            "expires_at": expires_at.isoformat(),
            "approver_id": "",
            "approver_type": "",
            "status": "PENDING",
            "created_at": _utcnow_iso(),
        }
        self.store.save_approval(approval)
        self.store.append_audit("APPROVAL_REQUESTED", principal_id,
                                approval_id, reason)
        return approval

    def approve(self, approval_id: str, approver: dict) -> dict:
        approval = self.store.get_approval(approval_id)
        if approval is None:
            return {"status": "DENIED", "reason": "APPROVAL_NOT_FOUND",
                    "approval_id": approval_id}
        if approval["status"] != "PENDING":
            return {"status": "DENIED", "reason": "APPROVAL_NOT_PENDING",
                    "approval_id": approval_id}
        # Human approval enforcement: agents cannot approve.
        if approver.get("principal_type") != "human":
            self.store.append_audit(
                "APPROVAL_REJECTED_AGENT", approver["principal_id"],
                approval_id, "AGENT_APPROVAL_NOT_HUMAN")
            return {"status": "DENIED", "reason": "AGENT_APPROVAL_NOT_HUMAN",
                    "approval_id": approval_id,
                    "detail": "An agent-generated approval is not human approval."}
        capability = get_capability(approval["capability"])
        if capability is None:
            return {"status": "DENIED", "reason": "UNKNOWN_CAPABILITY",
                    "approval_id": approval_id}
        approval["status"] = "APPROVED"
        approval["approver_id"] = approver["principal_id"]
        approval["approver_type"] = approver["principal_type"]
        self.store.save_approval(approval)
        self.store.append_audit("APPROVAL_GRANTED", approver["principal_id"],
                                approval_id, approval["reason"])
        # Issue the lease for the approved scope.
        lease_id = str(uuid.uuid4())
        lease = {
            "lease_id": lease_id,
            "principal_id": approval["principal_id"],
            "capability": approval["capability"],
            "resource_scope": approval["resource_scope"],
            "issued_at": _utcnow_iso(),
            "expires_at": approval["expires_at"],
            "issuer_id": approver["principal_id"],
            "policy_version": approval["policy_reference"],
            "approval_reference": approval_id,
            "revoked": False,
        }
        self.store.save_lease(lease)
        self.store.append_audit("LEASE_ISSUED", approver["principal_id"],
                                lease_id, approval_id)
        return {"status": "APPROVED", "reason": "OK",
                "approval_id": approval_id, "lease_id": lease_id,
                "lease": lease}
