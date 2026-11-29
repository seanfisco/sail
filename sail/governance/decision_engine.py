"""Decision engine — deterministic pipeline, fail closed.

Pipeline (always in this order):
  REQUEST -> AUTHENTICATE PRINCIPAL -> LOAD CONSTITUTION -> LOAD POLICY
  -> VALIDATE EVIDENCE -> CHECK CAPABILITY -> CHECK SCOPE -> CHECK LEASE
  -> CHECK APPROVAL -> DECISION -> AUDIT EVENT -> RECORD IN SYNAPSE

An LLM may explain a decision. An LLM may not approve a request.
Same policy version + request + evidence + state = same decision.
Any missing, invalid, expired or ambiguous input means DENY.

Decision states: APPROVED | DENIED | HOLD | ESCALATED | REVOKED | EXPIRED.
- APPROVED: every check passed.
- DENIED: a check failed (reason recorded in the audit log).
- HOLD: a protected capability is requested without a human approval
  reference — the request waits for a human, it is not approved.
- ESCALATED: evidence is present but ambiguous (currently unused in
  Genesis except for the explicit ambiguous-evidence path; kept as a
  defined state, not a silent approval).
- REVOKED: the lease backing the request was revoked.
- EXPIRED: the lease backing the request has expired.

Integration 1 (v1.1.0): every decision is also recorded in Synapse
Ledger as a GOVERNANCE_DECISION event (Integration Contract §5, §8).
Recording never changes the decision outcome — SAIL stays operable
when Synapse is unreachable — but the outcome is reported honestly:
synapse_recorded is False and synapse_evidence_status is UNKNOWN
when Synapse did not confirm the recording, and the failure is
recorded in SAIL's own audit log. Evidence references may cite
Synapse events ("synapse:<event_id>"); an unverifiable cited event
is UNKNOWN evidence and cannot support an APPROVED decision that
depends on it, and a hash-mismatched cited event is INVALID.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel

from ..capabilities.capability import get_capability
from ..capabilities.leases import CapabilityLease, validate_lease
from ..constitution.laws import CONSTITUTION_VERSION
from ..evidence.verification import request_fingerprint, verify_evidence
from ..ledger.synapse_adapter import SynapseAdapter
from .policy_engine import check_policy_version, load_policy


class EvaluateRequest(BaseModel):
    principal_id: str
    capability: str
    resource: str
    evidence_references: list[str] = []
    proof_reference: str | None = None
    policy_version: str | None = None
    approval_reference: str | None = None
    lease_id: str | None = None
    correlation_id: str | None = None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _decision_record(principal_id: str, capability: str, resource: str,
                     decision: str, policy_version: str,
                     evidence_references: list[str],
                     proof_reference: str | None,
                     verification_status: str) -> dict:
    return {
        "decision_id": str(uuid.uuid4()),
        "principal_id": principal_id,
        "capability": capability,
        "resource_scope": [resource],
        "decision": decision,
        "policy_version": policy_version,
        "evidence_references": list(evidence_references),
        "proof_reference": proof_reference,
        "verification_status": verification_status,
        "created_at": _utcnow().isoformat(),
    }


class DecisionEngine:
    def __init__(self, store, synapse=None):
        self.store = store
        # The adapter is env-configured (SYNAPSE_BASE_URL / SYNAPSE_API_KEY).
        # Passing synapse=None constructs the real client; tests may
        # inject a client backed by a mock transport or a dead URL.
        self.synapse = synapse if synapse is not None else SynapseAdapter()

    def evaluate(self, req: EvaluateRequest, principal: dict,
                 now: datetime | None = None) -> dict:
        """Decide, then record the decision in Synapse (best-effort,
        reported honestly). The decision outcome is never changed by
        the recording step."""
        record, lease_id = self._decide(req, principal, now)
        correlation_id = req.correlation_id or str(uuid.uuid4())
        record["correlation_id"] = correlation_id
        self._record_in_synapse(record, lease_id, correlation_id)
        return record

    def _record_in_synapse(self, record: dict, lease_id: str | None,
                           correlation_id: str) -> None:
        """Append the GOVERNANCE_DECISION event; attach the truthful
        recording status to the record and audit the outcome locally.
        Never raises: a recording failure must not crash evaluation."""
        try:
            result = self.synapse.record_decision(record, lease_id, correlation_id)
        except Exception as exc:  # defensive: the adapter must not raise
            result = {"status": "FAILED", "synapse_recorded": False,
                      "synapse_event_id": None,
                      "synapse_evidence_status": "UNKNOWN",
                      "reason": f"ADAPTER_ERROR:{type(exc).__name__}"}
        record["synapse_recorded"] = bool(result.get("synapse_recorded"))
        record["synapse_event_id"] = result.get("synapse_event_id")
        record["synapse_evidence_status"] = result.get(
            "synapse_evidence_status", "UNKNOWN")
        if not record["synapse_recorded"]:
            record["synapse_error"] = result.get("reason")
            self.store.append_audit(
                "SYNAPSE_RECORD_FAILED", record["principal_id"],
                record["decision_id"],
                result.get("reason", "UNKNOWN"))
        else:
            self.store.append_audit(
                "SYNAPSE_RECORD_OK", record["principal_id"],
                record["decision_id"], result.get("synapse_event_id") or "")

    def _decide(self, req: EvaluateRequest, principal: dict,
                now: datetime | None = None) -> tuple[dict, str | None]:
        """The deterministic decision pipeline. Returns
        (decision_record, effective_lease_id_or_None)."""
        now = now or _utcnow()
        now_iso = now.isoformat()
        effective_lease_id: str | None = None

        def deny(reason: str, verification_status: str = "INVALID") -> tuple[dict, str | None]:
            record = _decision_record(
                req.principal_id, req.capability, req.resource, "DENIED",
                CONSTITUTION_VERSION, req.evidence_references,
                req.proof_reference, verification_status)
            self.store.save_decision(record)
            self.store.append_audit("DECISION_DENIED", principal["principal_id"],
                                    record["decision_id"], reason)
            return {**record, "reason": reason}, effective_lease_id

        # 1. Authenticate: the authenticated principal must be the requester.
        if principal["principal_id"] != req.principal_id:
            return deny("PRINCIPAL_MISMATCH")
        # 2. Constitution / policy version.
        version_check = check_policy_version(req.policy_version)
        if not version_check["ok"]:
            return deny(version_check["reason"])
        policy_version = version_check["policy_version"]
        # 3. Load policy / capability.
        policy = load_policy(req.capability)
        if policy is None:
            return deny("UNKNOWN_CAPABILITY")
        # 4. Validate evidence, including Synapse-cited evidence.
        fingerprint = request_fingerprint(req.principal_id, req.capability,
                                          req.resource, policy_version)
        verifier = (self.synapse.verify_evidence_reference
                    if self.synapse is not None else None)
        evidence = verify_evidence(req.evidence_references,
                                   req.proof_reference, fingerprint,
                                   synapse_verifier=verifier)
        if evidence["synapse_invalid"]:
            return deny("EVIDENCE_INVALID", verification_status="INVALID")
        if policy.requires_evidence and evidence["synapse_unknown"]:
            return deny("EVIDENCE_UNKNOWN", verification_status="UNKNOWN")
        if policy.requires_evidence and not evidence["valid"]:
            return deny(evidence["reason"])
        if evidence["synapse_unknown"] or not evidence["valid"]:
            verification_status = "UNKNOWN"
        else:
            verification_status = "VERIFIED"
        # 5. Protected capability: human approval required. Without an
        #    approval reference the request is HELD, never approved.
        if policy.requires_human_approval and not req.approval_reference:
            record = _decision_record(
                req.principal_id, req.capability, req.resource, "HOLD",
                policy_version, req.evidence_references, req.proof_reference,
                verification_status)
            self.store.save_decision(record)
            self.store.append_audit("DECISION_HELD", principal["principal_id"],
                                    record["decision_id"],
                                    "HUMAN_APPROVAL_REQUIRED")
            return {**record, "reason": "HUMAN_APPROVAL_REQUIRED"}, None
        if policy.requires_human_approval and req.approval_reference:
            approval = self.store.get_approval(req.approval_reference)
            if approval is None or approval["status"] != "APPROVED":
                return deny("INVALID_APPROVAL_REFERENCE")
            if approval["principal_id"] != req.principal_id:
                return deny("APPROVAL_PRINCIPAL_MISMATCH")
            if approval["capability"] != req.capability:
                return deny("APPROVAL_CAPABILITY_MISMATCH")
        # 6. Lease check (when required).
        lease = None
        if policy.requires_lease:
            if req.lease_id:
                raw = self.store.get_lease(req.lease_id)
                if raw is None:
                    return deny("LEASE_NOT_FOUND")
                effective_lease_id = req.lease_id
                lease = CapabilityLease(
                    lease_id=raw["lease_id"], principal_id=raw["principal_id"],
                    capability=raw["capability"],
                    resource_scope=raw["resource_scope"],
                    issued_at=datetime.fromisoformat(raw["issued_at"]),
                    expires_at=datetime.fromisoformat(raw["expires_at"]),
                    issuer_id=raw["issuer_id"],
                    policy_version=raw["policy_version"],
                    approval_reference=raw["approval_reference"],
                    revoked=raw["revoked"])
                if lease.revoked:
                    record = _decision_record(
                        req.principal_id, req.capability, req.resource,
                        "REVOKED", policy_version, req.evidence_references,
                        req.proof_reference, verification_status)
                    self.store.save_decision(record)
                    self.store.append_audit(
                        "DECISION_REVOKED", principal["principal_id"],
                        record["decision_id"], "LEASE_REVOKED")
                    return {**record, "reason": "LEASE_REVOKED"}, effective_lease_id
                if now >= lease.expires_at:
                    record = _decision_record(
                        req.principal_id, req.capability, req.resource,
                        "EXPIRED", policy_version, req.evidence_references,
                        req.proof_reference, verification_status)
                    self.store.save_decision(record)
                    self.store.append_audit(
                        "DECISION_EXPIRED", principal["principal_id"],
                        record["decision_id"], "LEASE_EXPIRED")
                    return {**record, "reason": "LEASE_EXPIRED"}, effective_lease_id
                if not validate_lease(lease, req.principal_id, req.capability,
                                      req.resource, now):
                    return deny("LEASE_INVALID")
            else:
                raw = self.store.find_lease(req.principal_id, req.capability,
                                            req.resource, now_iso)
                if raw is None:
                    return deny("MISSING_LEASE")
                effective_lease_id = raw["lease_id"]
        # 7. Approved.
        record = _decision_record(
            req.principal_id, req.capability, req.resource, "APPROVED",
            policy_version, req.evidence_references, req.proof_reference,
            verification_status)
        self.store.save_decision(record)
        self.store.append_audit("DECISION_APPROVED", principal["principal_id"],
                                record["decision_id"], "OK")
        return {**record, "reason": "OK"}, effective_lease_id
