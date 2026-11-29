# API Specification — SAIL 1.1.0

Base: `http://127.0.0.1:8002`. All endpoints except health require the
`X-Api-Key` header for a known principal. Responses are JSON.
Decision records follow CONTRACTS.md section 3 exactly. Integration
Contract v1.0 governs cross-service behaviour: contract_version
`1.0`, payload schema `governance.decision/1.0`.

## GET /api/v1/governance/health

No key required. Returns service, version (`1.1.0`),
`contract_version` (`1.0`), `payload_schemas`
(`["governance.decision/1.0"]`), authority id, the Synapse adapter
status (`INTEGRATED`) and `synapse_base_url`.

## GET /api/v1/governance/constitution

Returns `policy_version`, `constitution_hash`, and the seven laws.

## GET /api/v1/governance/integrity

Returns the constitution, audit-chain verification
(`valid`, `verified_events`, `failed_event`), counts of audit events,
decisions and leases, the Synapse adapter status (`INTEGRATED`) and
`synapse_base_url`, and overall status (HEALTHY or FAILED).

## Synapse integration

- Every decision from `POST /api/v1/governance/evaluate` is
  appended to Synapse Ledger as a `GOVERNANCE_DECISION` event
  (payload schema `governance.decision/1.0`). The Synapse event id
  is the decision id, so re-submission is idempotent.
- Response fields added in 1.1.0: `correlation_id` (supplied by
  the caller or generated), `synapse_recorded` (bool),
  `synapse_event_id`, `synapse_evidence_status`
  (`VERIFIED` / `INVALID` / `UNKNOWN`), and on failure
  `synapse_error` (a contract §6 code, never a secret).
- Evidence references may cite Synapse events as
  `synapse:<event_id>`. SAIL fetches the event and recomputes its
  SHA-256 content hash. A hash mismatch is INVALID evidence and
  the request is DENIED with reason `EVIDENCE_INVALID`. An event
  that cannot be resolved (absent, or Synapse unreachable) is
  UNKNOWN evidence: if the capability requires evidence the
  request is DENIED with reason `EVIDENCE_UNKNOWN`; otherwise the
  decision's `verification_status` is UNKNOWN. UNKNOWN evidence
  never supports an approval that depends on it.
- Configuration: `SYNAPSE_BASE_URL` (default
  `http://127.0.0.1:8000`), `SYNAPSE_API_KEY` (default the Synapse
  dev placeholder). Retries: at most 3 attempts with backoff, only
  for retryable errors, reusing the same idempotency key.
- Aegis, Ralph5Ultra, Oddkin, and Nexus are NOT connected in
  1.1.0; their adapters remain UNINTEGRATED (not present in SAIL —
  those integrations are Phase 2, Integrations 2–5).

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

`correlation_id` (optional, UUID) is propagated to the Synapse
record; when omitted SAIL generates one. `evidence_references`
may include `synapse:<event_id>` entries (see "Synapse
integration" below).

Response: the decision record plus a `reason` field, plus the
1.1.0 Synapse fields (`correlation_id`, `synapse_recorded`,
`synapse_event_id`, `synapse_evidence_status`, and on recording
failure `synapse_error`). Decision is one of APPROVED, DENIED,
HOLD, ESCALATED, REVOKED, EXPIRED. A denied request caused by
unverifiable Synapse evidence has reason `EVIDENCE_UNKNOWN`
(absent/unreachable) or `EVIDENCE_INVALID` (hash mismatch).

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
