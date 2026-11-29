# API Specification — SAIL 1.0.0

Base: `http://127.0.0.1:8002`. All endpoints except health require the
`X-Api-Key` header for a known principal. Responses are JSON.
Decision records follow CONTRACTS.md section 3 exactly.

## GET /api/v1/governance/health

No key required. Returns service, version, authority id, and the
Synapse adapter status (`UNINTEGRATED`).

## GET /api/v1/governance/constitution

Returns `policy_version`, `constitution_hash`, and the seven laws.

## GET /api/v1/governance/integrity

Returns the constitution, audit-chain verification
(`valid`, `verified_events`, `failed_event`), counts of audit events,
decisions and leases, the Synapse adapter status, and overall status
(HEALTHY or FAILED).

## POST /api/v1/governance/evaluate

Body:

```json
{
  "principal_id": "agent:muse",
  "capability": "ledger:read",
  "resource": "project:alpha:repo",
  "evidence_references": ["evidence:test-1"],
  "proof_reference": "<hmac-sha256 hex, optional>",
  "policy_version": "constitution-1.0",
  "approval_reference": "<approval id, required for protected capabilities>",
  "lease_id": "<lease id>"
}
```

Proof: HMAC-SHA256 (secret `SAIL_HMAC_SECRET`, dev default in
`sail/evidence/proof.py`) over canonical JSON of
`{"principal_id", "capability", "resource", "policy_version"}` with
sorted keys, separators `(",", ":")`, UTF-8.

Response: the decision record plus a `reason` field. Decision is one
of APPROVED, DENIED, HOLD, ESCALATED, REVOKED, EXPIRED.

## POST /api/v1/governance/approvals

Create a pending human-approval request. Body: `principal_id`,
`capability`, `resource_scope`, `reason`, `policy_reference`,
`evidence_references`, `expires_at` (UTC ISO-8601). The requesting
principal must match the authenticated principal. Returns the
approval record with status PENDING.

## POST /api/v1/governance/approve

Body: `{"approval_id": "..."}`. The authenticated approver must be a
human principal; an agent approver gets 403
AGENT_APPROVAL_NOT_HUMAN. On success returns the approval and the
newly issued lease (`lease_id`).

## POST /api/v1/governance/revoke

Body: `{"lease_id": "..."}`. Marks the lease revoked (irreversible),
audited. Unknown or already-revoked leases return 404.

## GET /api/v1/governance/decisions

All recorded decisions, in order.

## GET /api/v1/governance/leases

All leases, including revoked ones (revoked flag shown).

## GET /api/v1/governance/approvals

All approval requests with their status (PENDING / APPROVED).
