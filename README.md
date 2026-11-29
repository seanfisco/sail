# SAIL — Sovereign Autonomous Infrastructure Layer

Version: 1.0.0 Genesis. Deterministic constitutional governance and
capability authorization. SAIL is the single authoritative governance
engine for the ecosystem. It is NOT an LLM-based policy engine: an
LLM may explain a decision, never approve one.

## What SAIL does

- Evaluates authorization requests deterministically: same policy
  version + request + evidence + state = same decision.
- Issues scoped, time-limited, revocable capability leases — only
  after human approval where the capability requires it.
- Fails closed: missing, invalid, expired or ambiguous authorization
  means DENY.
- Records every decision in its own append-only, hash-chained SQLite
  audit log (CONTRACTS.md audit-record shape, v1.0).
- Refuses self-amendment: no agent may modify its own governing
  authority; protected changes need explicit human authorization.

## What SAIL does not do

- It does not execute the action it authorizes. It authorizes only.
- It does not record to Synapse Ledger: the Synapse adapter is an
  explicit UNINTEGRATED stub (Synapse is being rebuilt separately).
  Governance decisions are recorded in SAIL's own audit log instead.
- It does not approve on behalf of a human. An agent-generated
  approval is not human approval.

## Run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn sail.main:app --host 127.0.0.1 --port 8002
```

Health: `GET /api/v1/governance/health` (no key required).
All other endpoints require `X-Api-Key` for a known principal.

Dev-only keys (rotate before any non-local use):
`human:sean` → `sail-dev-human-sean`, `agent:muse` →
`sail-dev-agent-muse`, `agent:ralph` → `sail-dev-agent-ralph`,
`service:nexus` → `sail-dev-service-nexus`.

## Test it

```bash
.venv/bin/python -m pytest tests/ -q
# 22 passed, 0 failed (verified 2026-11-29)
```

## Flow

1. Request an approval: `POST /api/v1/governance/approvals`
   (requesting principal, capability, scope, reason, evidence, expiry).
2. A human approves it: `POST /api/v1/governance/approve` — this
   issues the capability lease.
3. Evaluate a request: `POST /api/v1/governance/evaluate` with the
   lease id, evidence references, and an HMAC proof (see
   API_SPECIFICATION.md for how to build the proof).
4. Revoke a lease: `POST /api/v1/governance/revoke`.

## Documents

- CONSTITUTION.md, AUTHORITY_MODEL.md, CAPABILITY_SPEC.md,
  POLICY_SPEC.md, API_SPECIFICATION.md, THREAT_MODEL.md,
  TEST_REPORT.md, BUILD_REPORT.md, KNOWN_LIMITATIONS.md,
  ARCHITECTURE.md
- Shared contracts: `../ecosystem/CONTRACTS.md` (version 1.0)
