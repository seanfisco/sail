# Policy Specification — SAIL 1.0.0

Current policy version: `constitution-1.0` (same as the constitution
version). Policies are the capability catalogue in
`sail/capabilities/capability.py`, loaded by
`sail/governance/policy_engine.py`.

## Decision pipeline

```
REQUEST
→ AUTHENTICATE PRINCIPAL
→ LOAD CONSTITUTION
→ LOAD POLICY
→ VALIDATE EVIDENCE
→ CHECK CAPABILITY
→ CHECK SCOPE
→ CHECK LEASE
→ CHECK APPROVAL
→ DECISION
→ AUDIT EVENT
```

Every step is deterministic. The same policy version + request +
evidence + state produces the same decision.

## Policy version changes

A request that names no policy version is evaluated under the
current version. A request that names a different version is denied
with POLICY_VERSION_MISMATCH — it is never silently re-evaluated
under another version. A policy change is an explicit version bump,
recorded in the audit log; it never silently alters past decisions.

## Evidence rules

- If a policy requires evidence and none is supplied: DENIED
  (MISSING_EVIDENCE).
- If a proof_reference is supplied and does not recompute as an
  HMAC-SHA256 over the canonical request fingerprint (principal,
  capability, resource, policy version): DENIED (INVALID_SIGNATURE).
- A valid proof is evidence, not authority: it never approves a
  request on its own. Policy, scope, lease and approval checks still
  run.

## Fail-closed table

| Situation | Decision |
|---|---|
| Unknown capability | DENIED |
| Unknown / unauthenticated principal | 401, no decision |
| Principal mismatch | DENIED |
| Missing evidence | DENIED |
| Invalid proof | DENIED |
| Missing lease (lease required) | DENIED |
| Expired lease | EXPIRED |
| Revoked lease | REVOKED |
| Scope outside lease | DENIED |
| Protected capability, no human approval | HOLD |
| Protected capability, invalid approval reference | DENIED |
| Policy version mismatch | DENIED |
