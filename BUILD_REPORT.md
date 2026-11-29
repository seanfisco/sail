# Build Report — SAIL 1.0.0 Genesis

Date: 2026-11-29. Spend: $0. Mode: read-only governance (SAIL
authorizes; it does not execute authorized actions).

## Files created (44, excluding .venv, __pycache__, and runtime sail.db)

Docs (12): README.md, CONSTITUTION.md, AUTHORITY_MODEL.md,
CAPABILITY_SPEC.md, POLICY_SPEC.md, API_SPECIFICATION.md,
THREAT_MODEL.md, TEST_REPORT.md, BUILD_REPORT.md (this file),
KNOWN_LIMITATIONS.md, ARCHITECTURE.md, .gitignore

Config / packaging (3): requirements.txt, Dockerfile, docker-compose.yml

Source (27): sail/__init__.py, sail/main.py, sail/db.py,
sail/api/__init__.py, sail/api/routes.py,
sail/constitution/__init__.py, sail/constitution/laws.py,
sail/constitution/immutable_rules.py,
sail/constitution/amendment_control.py,
sail/governance/__init__.py, sail/governance/policy_engine.py,
sail/governance/decision_engine.py, sail/governance/approval_engine.py,
sail/governance/authority_registry.py,
sail/capabilities/__init__.py, sail/capabilities/capability.py,
sail/capabilities/leases.py, sail/capabilities/revocation.py,
sail/capabilities/delegation.py,
sail/identity/__init__.py, sail/identity/principals.py,
sail/identity/authentication.py,
sail/evidence/__init__.py, sail/evidence/proof.py,
sail/evidence/verification.py,
sail/ledger/__init__.py, sail/ledger/synapse_adapter.py

Tests (2): tests/__init__.py, tests/test_sail.py

Total Python: 1,677 lines (source + tests).

## Files modified

None. `~/workspace/your_files/sovereign-nexus/` was not touched.
No other project was touched. No Synapse Ledger code was copied or
imported — SAIL's Synapse adapter is an explicit UNINTEGRATED stub.

## Contracts followed

`../ecosystem/CONTRACTS.md` v1.0: governance-decision shape
(section 3), capability-lease shape and validity rules (section 4),
audit-record shape, hash-chained and append-only (section 5),
identity shape (section 1), and the dependency rule that adapters to
not-yet-built systems must be explicit stubs reporting UNINTEGRATED.

## Tests

22 passed, 0 failed, 0 skipped. See TEST_REPORT.md.

## Server smoke test

Passed (see TEST_REPORT.md): health, constitution, integrity and a
fail-closed evaluate, on port 8002 with a temporary database.

## Limitations

See KNOWN_LIMITATIONS.md. The material ones: dev-only API keys and
HMAC secret; SQLite (not PostgreSQL) in Genesis; Synapse adapter is
a stub; docker-compose.yml was written but not run (Docker
unavailable here); no rate limiting.
