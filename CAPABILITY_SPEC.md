# Capability Specification — SAIL 1.0.0

Lease shape follows CONTRACTS.md section 4 exactly:

```json
{
  "lease_id": "string",
  "principal_id": "string",
  "capability": "string",
  "resource_scope": ["string"],
  "issued_at": "UTC ISO-8601",
  "expires_at": "UTC ISO-8601",
  "issuer_id": "string",
  "policy_version": "string",
  "approval_reference": "string",
  "revoked": false
}
```

## Validity

A lease is valid only if: not revoked, principal matches, capability
matches, now < expires_at, and resource is in resource_scope.
`validate_lease()` in `sail/capabilities/leases.py` implements this
exactly, plus the documented wildcard rule below.

## Wildcard semantics (explicit)

- An entry ending in `:*` matches any resource with that prefix:
  `project:alpha:*` matches `project:alpha:repo`.
- A bare `*` is never a valid scope entry and is rejected at lease
  creation validation (`validate_scope_entry`).

## Capability catalogue

| Capability | Evidence | Human approval | Lease | Protected |
|---|---|---|---|---|
| ledger:read | required | no | required | no |
| ledger:append | required | no | required | no |
| build:execute | required | no | required | no |
| memory:write | required | no | required | no |
| security:remediate | required | yes | required | yes |
| system:deploy | required | yes | required | yes |
| governance:amend | required | yes | no (approval only) | yes |

Unknown capabilities are never granted — evaluating one returns DENIED.

## Revocation

Revoking a lease is immediate and irreversible in Genesis. A revoked
lease never becomes valid again; a new lease requires a new human
approval. Revocation is recorded in the audit log.

## Delegation

A lease may be delegated only when it explicitly permits delegation
(Genesis leases do not, unless issued with it), the delegatee is a
known principal, the capability is identical, the delegated scope is
a subset of the original, and the delegated expiry is no later than
the original. Any violation is rejected as DELEGATION_ESCALATION (or
DELEGATION_NOT_PERMITTED / UNKNOWN_PRINCIPAL). Delegation never
widens scope, extends time, or changes capability.
