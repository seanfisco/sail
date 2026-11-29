# SAIL — Sovereign Autonomous Infrastructure Layer

Version: 1.1.0 (Integration 1). Deterministic constitutional governance and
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
  audit log (CONTRACTS.md audit-record shape, v1.0) **and** in Synapse
  Ledger as a `GOVERNANCE_DECISION` event (Integration Contract v1.0,
  §5 and §8; see "Synapse integration" below).
- Verifies Synapse-cited evidence: an `evidence_references` entry of
  the form `synapse:<event_id>` is fetched from Synapse and its
  content hash recomputed. Unverifiable evidence is UNKNOWN and
  cannot support an approval that depends on it; hash-mismatched
  evidence is INVALID.
- Refuses self-amendment: no agent may modify its own governing
  authority; protected changes need explicit human authorization.

## What SAIL does not do

- It does not execute the action it authorizes. It authorizes only.
- It does not approve on behalf of a human. An agent-generated
  approval is not human approval.
- It does not record to Aegis, Ralph5Ultra, Oddkin, or Nexus: those
  integrations are not built yet (Phase 2, Integrations 2–5).

## Synapse integration (1.1.0)

Every decision from `POST /api/v1/governance/evaluate` is appended
to Synapse Ledger (payload schema `governance.decision/1.0`) with
the decision id as the Synapse event id, so re-submission is
idempotent. The response carries `synapse_recorded`,
`synapse_event_id`, `synapse_evidence_status`
(VERIFIED / INVALID / UNKNOWN) and `correlation_id`.

Configuration (environment, all optional):
- `SYNAPSE_BASE_URL` — Synapse HTTP base URL, default
  `http://127.0.0.1:8000`.
- `SYNAPSE_API_KEY` — Synapse API key, default the Synapse dev
  placeholder `synapse-local-only-change-me` (rotate before any
  non-local use; never put a real key in code).

Failure modes: if Synapse is unreachable, returns an error, or the
recorded event fails hash verification, the decision outcome is
unchanged (SAIL stays operable without Synapse) but the response
reports `synapse_recorded: false` and
`synapse_evidence_status: "UNKNOWN"`, and the failure is recorded
in SAIL's own audit log as `SYNAPSE_RECORD_FAILED`. SAIL never
claims a decision is recorded in Synapse when it is not.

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
# 39 passed, 0 failed (verified 2026-11-29): 22 Genesis tests,
# 11 Synapse adapter unit tests, 6 live Synapse↔SAIL tests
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
