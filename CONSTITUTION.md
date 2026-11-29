# Constitution — SAIL 1.0.0

Policy version: `constitution-1.0`. The constitution is data with a
deterministic SHA-256 hash (see `sail/constitution/laws.py`); the
running engine reports its hash at `GET /api/v1/governance/constitution`
and `GET /api/v1/governance/integrity`.

## Laws

| Law | Title | Immutable |
|---|---|---|
| LAW 000 | AUTHORITY NON-SELF-AMENDMENT — No autonomous agent can modify its own governing authority. | Yes |
| LAW 001 | HUMAN SOVEREIGNTY — Protected constitutional changes require explicit human authorization. | Yes |
| LAW 002 | LEAST PRIVILEGE — Agents receive only the capabilities necessary for an approved task. | No |
| LAW 003 | CAPABILITY LEASES — All delegated authority must be scoped, time-limited, and revocable. | No |
| LAW 004 | EVIDENCE REQUIREMENT — Every authorization decision must have verifiable evidence. | No |
| LAW 005 | FAIL CLOSED — Missing, invalid, expired, or ambiguous authorization means DENY. | No |
| LAW 006 | AUDITABILITY — Every governance decision must produce an auditable record. | No |

## Amendment control

- Only a human principal may propose an amendment. An agent
  proposing one is self-amendment and is rejected (LAW 000).
- LAW 000 and LAW 001 are immutable and cannot be amended by anyone.
- A proposal requires an explicit human approval reference.
- A proposal is recorded as a proposal only. It never applies itself;
  application requires separate human approval. In Genesis no
  proposal is applied automatically.
- Every proposal outcome is written to the audit log.

## Decision states

APPROVED, DENIED, HOLD, ESCALATED, REVOKED, EXPIRED. HOLD means a
protected capability was requested without a human approval
reference — the request waits for a human; it is not approved.
