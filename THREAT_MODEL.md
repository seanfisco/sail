# Threat Model — SAIL 1.0.0

## Assets

- The constitution (LAW 000–006) and its hash.
- Capability leases and the approval queue.
- The append-only audit log (SQLite, hash-chained).
- Principal API keys and the HMAC proof secret.

## Threats and mitigations

| Threat | Mitigation |
|---|---|
| Agent grants itself authority | No self-grant path exists; leases issue only from a human-approved approval; agent approvers rejected. |
| Agent rewrites the constitution | Amendment control rejects agent proposers (SELF_AMENDMENT_REJECTED); LAW 000/001 are immutable; no API mutates the constitution. |
| Agent bypasses human approval | Protected capabilities return HOLD without an approval reference; invalid references are denied; approval records are checked for principal and capability match. |
| Stolen / forged evidence | Proofs are HMAC-SHA256 over a canonical fingerprint; invalid proofs are denied; evidence is checked, never trusted on claim. |
| Expired or revoked lease reuse | `validate_lease` checks expiry and revocation on every evaluation; decisions record EXPIRED / REVOKED. |
| Scope escalation | Resource must be in the lease scope (exact or explicit `:*` prefix wildcard); bare `*` is rejected; delegation requires a subset scope. |
| Delegation escalation | Delegation requires explicit permission, same capability, subset scope, no expiry extension, known delegatee. |
| Audit log tampering | Hash-chained audit records; `verify_audit_chain` detects hash mismatch and broken previous-hash links (tested). |
| Confused deputy (wrong principal) | Authenticated principal must match the request's principal_id (PRINCIPAL_MISMATCH). |
| Policy confusion | Requests naming a different policy version are denied, never silently re-evaluated. |
| Synapse treated as connected | The adapter is an explicit UNINTEGRATED stub; no Synapse code is imported or copied. |

## Residual risks (see KNOWN_LIMITATIONS.md)

- Dev-only API keys and HMAC secret in code; must be rotated before
  any non-local use.
- Single shared SQLite file; no multi-writer hardening beyond WAL
  and per-append transactions.
- No rate limiting or per-principal lockout in Genesis.
