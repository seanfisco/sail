# Test Report — SAIL 1.0.0 Genesis

Date: 2026-11-29. Command: `cd ~/workspace/your_files/sail &&
.venv/bin/python -m pytest tests/ -q`
Environment: Python 3.12.3, FastAPI 0.165.0, pytest 9.2.0.

## Result

- Tests executed: 22
- Tests passed: 22
- Tests failed: 0
- Tests skipped: 0

One test initially failed during the build (the test passed a
Principal model where the amendment function expects a dict); the
test was fixed, no production code was changed to make it pass.

## Tests (tests/test_sail.py)

| Test | Covers |
|---|---|
| test_health_and_constitution | Constitution endpoint, 7 laws, LAW 000 immutable |
| test_auth_required_and_wrong_key_rejected | 401 for missing / wrong API key |
| test_principal_mismatch_is_denied_not_approved | Authenticated principal must match requester |
| test_unknown_capability_denied | Unknown capability fails closed |
| test_missing_evidence_denied | Evidence requirement |
| test_invalid_signature_denied | Invalid HMAC proof |
| test_missing_lease_denied | Lease requirement |
| test_policy_version_change_denied | Policy version mismatch |
| test_approved_flow_and_determinism | Approval → human approve → lease → APPROVED; same request, same decision |
| test_decisions_and_leases_are_listed | Decisions / leases endpoints |
| test_expired_lease_reports_expired | EXPIRED state |
| test_revoked_lease_reports_revoked | Revocation, REVOKED state, double-revoke rejected |
| test_scope_escalation_denied | Resource outside lease scope |
| test_validate_lease_unit_cases | Revoked / wrong principal / wrong capability / expired / wrong resource / wildcard scope / bare `*` rejected |
| test_delegation_restrictions | Delegation not permitted, valid subset, scope / capability / expiry escalation, unknown delegatee |
| test_agent_approval_is_not_human_approval | Agent approve → 403; human approve → APPROVED, lease issued |
| test_protected_capability_held_without_human_approval | HOLD without approval reference; DENIED with bogus reference |
| test_unauthorized_capability_grant_denied | Agent without lease/approval cannot get a protected capability |
| test_self_amendment_rejection | Agent proposal, immutable LAW 000, missing human approval, valid proposal, unknown law |
| test_audit_chain_valid_and_tamper_detected | Hash chain valid; direct SQLite tamper detected |
| test_integrity_endpoint | Integrity endpoint, HEALTHY, Synapse UNINTEGRATED |
| test_synapse_adapter_is_unintegrated_stub | Stub reports UNINTEGRATED, records nothing in Synapse |

## Server smoke test (separate from pytest)

Uvicorn started on 127.0.0.1:8002 with a temporary database
(`/tmp/sail-smoke.db`), then stopped:
- GET /api/v1/governance/health → 200, `{"service":"sail","version":"1.0.0","authority":"sail","synapse_adapter":"UNINTEGRATED"}`
- GET /api/v1/governance/constitution → 200, constitution-1.0, 7 laws
- GET /api/v1/governance/integrity → 200
- POST /api/v1/governance/evaluate (no lease) → 200, DENIED / MISSING_LEASE (fail-closed, as designed)

No test was reported as passing without being executed.

## Integration 1 — Synapse ↔ SAIL (1.1.0), verified 2026-11-29

Suite: **39 passed, 0 failed** (run twice, same result).
- 22 Genesis tests, unchanged in behaviour, except the two
  stub-era assertions updated for the real client:
  `test_integrity_endpoint` now expects `synapse_adapter`
  `INTEGRATED`; `test_synapse_adapter_is_unintegrated_stub`
  replaced by `test_synapse_adapter_is_integrated_client`.
- 11 new adapter unit tests (`tests/test_synapse_adapter.py`,
  httpx.MockTransport, no live server): record success with
  hash verification by re-fetch, duplicate 409 resolved as
  RECORDED_DUPLICATE, unreachable Synapse fails closed
  (SERVICE_UNAVAILABLE, UNKNOWN), server 500 fails closed,
  evidence verification VERIFIED / HASH_MISMATCH→INVALID /
  absent→UNKNOWN / malformed→INVALID, chain verification.
- 6 new live tests (`tests/test_integration_synapse.py`): both
  services run as real uvicorn subprocesses on 127.0.0.1:18080
  (Synapse) and 18082 (SAIL), plus a second SAIL on 18083 pointed
  at a dead Synapse URL; all stopped afterwards. APPROVED decision
  recorded as a verifiable Synapse event (hash recomputed with an
  independent canonical implementation); DENIED decision recorded;
  Synapse unreachable → APPROVED decision with
  synapse_recorded=false, UNKNOWN, no crash; absent cited evidence
  → DENIED / EVIDENCE_UNKNOWN; tampered cited evidence (payload
  edited directly in Synapse's SQLite) → DENIED /
  EVIDENCE_INVALID; idempotent re-submission (adapter-level and
  raw append) creates no duplicate event.

One real bug found and fixed during testing: constructing
httpx.Client with the runtime's proxy environment raised
InvalidURL on a bracketed IPv6 NO_PROXY entry. The adapter now
builds its client with trust_env=False (it only ever talks to a
local Synapse URL). One test-design fix: the DENIED-recording
test first used a resource already covered by the APPROVED test's
lease (find_lease returned it), so it now evaluates against an
unleased resource.
