# Architecture — SAIL 1.0.0

Python 3.12, FastAPI, Pydantic, SQLite (WAL mode). No PostgreSQL in
Genesis: the store is SQLite by design for this slice, with a schema
that maps directly to a PostgreSQL port later. No external services.

## Layout

```
sail/                 project root
├── sail/             Python package
│   ├── main.py       entry point (uvicorn sail.main:app, port 8002)
│   ├── db.py         SQLite store: principals, leases, decisions,
│   │                 approvals, hash-chained append-only audit log
│   ├── constitution/ laws.py, immutable_rules.py, amendment_control.py
│   ├── governance/   policy_engine.py, decision_engine.py,
│   │                 approval_engine.py, authority_registry.py
│   ├── capabilities/ capability.py, leases.py, revocation.py,
│   │                 delegation.py
│   ├── identity/     principals.py, authentication.py
│   ├── evidence/     proof.py (HMAC), verification.py
│   ├── ledger/       synapse_adapter.py (UNINTEGRATED stub)
│   └── api/          routes.py (FastAPI app factory)
├── tests/            test_sail.py (22 tests)
├── requirements.txt, Dockerfile, docker-compose.yml
└── docs (see README.md)
```

## Data ownership

- SAIL owns: principals, policies, leases, decisions, approvals,
  its own audit log.
- SAIL does not own: ledger events (Synapse's domain — stub only),
  security findings (Aegis), memory (Oddkin), builds (Ralph5Ultra).
- Decisions reference evidence by reference string; SAIL verifies
  HMAC proofs but does not store other systems' data.

## Decision flow

See POLICY_SPEC.md. The decision engine is a pure function of
(policy version, request, evidence, store state); the API layer only
authenticates and serializes. The audit log is appended inside the
same flow as the decision is recorded, so no decision exists without
an audit record.
