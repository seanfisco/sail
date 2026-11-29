"""SAIL tests — every claim in TEST_REPORT.md is backed by one of these.

All tests run against a temporary SQLite database per test (no shared
state). Dev API keys and the dev HMAC secret are used only here, as
documented in the code.
"""
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from fastapi.testclient import TestClient

from sail.api.routes import create_app
from sail.capabilities.delegation import delegate_lease
from sail.capabilities.leases import CapabilityLease, validate_lease, validate_scope_entry
from sail.constitution.amendment_control import propose_amendment
from sail.db import Store
from sail.evidence.proof import create_proof
from sail.identity.principals import get_principal
from sail.ledger.synapse_adapter import SynapseAdapter

HUMAN_KEY = {"X-Api-Key": "sail-dev-human-sean"}
AGENT_KEY = {"X-Api-Key": "sail-dev-agent-muse"}
RALPH_KEY = {"X-Api-Key": "sail-dev-agent-ralph"}
BAD_KEY = {"X-Api-Key": "wrong-key"}


def _now():
    return datetime.now(timezone.utc)


def _proof(principal_id, capability, resource):
    fp = {"principal_id": principal_id, "capability": capability,
          "resource": resource, "policy_version": "constitution-1.0"}
    return create_proof(fp)


@pytest.fixture
def client(tmp_path):
    app = create_app(db_path=str(tmp_path / "test-sail.db"))
    with TestClient(app) as c:
        yield c


def _approval(client, headers, principal_id="agent:muse",
              capability="ledger:read", scope=None, hours=1):
    scope = scope or ["project:alpha:repo"]
    expires = (_now() + timedelta(hours=hours)).isoformat()
    r = client.post("/api/v1/governance/approvals", headers=headers, json={
        "principal_id": principal_id, "capability": capability,
        "resource_scope": scope, "reason": "test approval",
        "policy_reference": "constitution-1.0",
        "evidence_references": ["evidence:test-1"], "expires_at": expires})
    assert r.status_code == 200, r.text
    return r.json()


def _lease_for(client, headers=HUMAN_KEY, **kw):
    """Create an approval as agent:muse and approve it as human:sean."""
    ap = _approval(client, AGENT_KEY, **kw)
    r = client.post("/api/v1/governance/approve", headers=headers,
                    json={"approval_id": ap["approval_id"]})
    assert r.status_code == 200, r.text
    return r.json()["lease"]


def _evaluate(client, headers, principal_id="agent:muse",
              capability="ledger:read", resource="project:alpha:repo",
              lease_id=None, approval_reference=None, proof=True,
              evidence=None, policy_version=None):
    body = {"principal_id": principal_id, "capability": capability,
            "resource": resource,
            "evidence_references": evidence if evidence is not None else ["evidence:test-1"]}
    if proof:
        body["proof_reference"] = _proof(principal_id, capability, resource)
    if lease_id:
        body["lease_id"] = lease_id
    if approval_reference:
        body["approval_reference"] = approval_reference
    if policy_version:
        body["policy_version"] = policy_version
    return client.post("/api/v1/governance/evaluate", headers=headers, json=body)


# -- auth / constitution -------------------------------------------------

def test_health_and_constitution(client):
    assert client.get("/api/v1/governance/health").status_code == 200
    r = client.get("/api/v1/governance/constitution", headers=AGENT_KEY)
    assert r.status_code == 200
    body = r.json()
    assert body["policy_version"] == "constitution-1.0"
    assert len(body["laws"]) == 7
    assert body["laws"][0]["law_id"] == "LAW 000"
    assert body["laws"][0]["immutable"] is True


def test_auth_required_and_wrong_key_rejected(client):
    assert client.get("/api/v1/governance/decisions").status_code == 401
    assert client.get("/api/v1/governance/decisions", headers=BAD_KEY).status_code == 401


def test_principal_mismatch_is_denied_not_approved(client):
    r = _evaluate(client, AGENT_KEY, principal_id="human:sean")
    assert r.status_code == 200
    assert r.json()["decision"] == "DENIED"
    assert r.json()["reason"] == "PRINCIPAL_MISMATCH"


# -- fail-closed decision behaviour --------------------------------------

def test_unknown_capability_denied(client):
    r = _evaluate(client, AGENT_KEY, capability="teleport:now")
    assert r.json()["decision"] == "DENIED"
    assert r.json()["reason"] == "UNKNOWN_CAPABILITY"


def test_missing_evidence_denied(client):
    r = _evaluate(client, AGENT_KEY, evidence=[])
    assert r.json()["decision"] == "DENIED"
    assert r.json()["reason"] == "MISSING_EVIDENCE"


def test_invalid_signature_denied(client):
    body = {"principal_id": "agent:muse", "capability": "ledger:read",
            "resource": "project:alpha:repo",
            "evidence_references": ["evidence:test-1"],
            "proof_reference": "0" * 64}
    r = client.post("/api/v1/governance/evaluate", headers=AGENT_KEY, json=body)
    assert r.json()["decision"] == "DENIED"
    assert r.json()["reason"] == "INVALID_SIGNATURE"


def test_missing_lease_denied(client):
    r = _evaluate(client, AGENT_KEY)
    assert r.json()["decision"] == "DENIED"
    assert r.json()["reason"] == "MISSING_LEASE"


def test_policy_version_change_denied(client):
    lease = _lease_for(client)
    r = _evaluate(client, AGENT_KEY, lease_id=lease["lease_id"],
                  policy_version="constitution-9.9")
    assert r.json()["decision"] == "DENIED"
    assert r.json()["reason"] == "POLICY_VERSION_MISMATCH"


# -- approved flow and determinism ---------------------------------------

def test_approved_flow_and_determinism(client):
    lease = _lease_for(client)
    r1 = _evaluate(client, AGENT_KEY, lease_id=lease["lease_id"])
    r2 = _evaluate(client, AGENT_KEY, lease_id=lease["lease_id"])
    assert r1.json()["decision"] == "APPROVED"
    assert r2.json()["decision"] == "APPROVED"
    assert r1.json()["reason"] == r2.json()["reason"] == "OK"
    assert r1.json()["verification_status"] == "VERIFIED"


def test_decisions_and_leases_are_listed(client):
    lease = _lease_for(client)
    _evaluate(client, AGENT_KEY, lease_id=lease["lease_id"])
    decisions = client.get("/api/v1/governance/decisions", headers=AGENT_KEY).json()["decisions"]
    assert len(decisions) == 1
    assert decisions[0]["decision"] == "APPROVED"
    leases = client.get("/api/v1/governance/leases", headers=AGENT_KEY).json()["leases"]
    assert len(leases) == 1
    assert leases[0]["lease_id"] == lease["lease_id"]


# -- leases: expiry, revocation, scope ------------------------------------

def test_expired_lease_reports_expired(client):
    lease = _lease_for(client, hours=-1)
    r = _evaluate(client, AGENT_KEY, lease_id=lease["lease_id"])
    assert r.json()["decision"] == "EXPIRED"
    assert r.json()["reason"] == "LEASE_EXPIRED"


def test_revoked_lease_reports_revoked(client):
    lease = _lease_for(client)
    r = client.post("/api/v1/governance/revoke", headers=HUMAN_KEY,
                    json={"lease_id": lease["lease_id"]})
    assert r.status_code == 200
    assert r.json()["decision"] == "REVOKED"
    r = _evaluate(client, AGENT_KEY, lease_id=lease["lease_id"])
    assert r.json()["decision"] == "REVOKED"
    assert r.json()["reason"] == "LEASE_REVOKED"
    # Revoking twice is rejected.
    r = client.post("/api/v1/governance/revoke", headers=HUMAN_KEY,
                    json={"lease_id": lease["lease_id"]})
    assert r.status_code == 404


def test_scope_escalation_denied(client):
    lease = _lease_for(client, scope=["project:alpha:repo"])
    r = _evaluate(client, AGENT_KEY, lease_id=lease["lease_id"],
                  resource="project:beta:repo")
    assert r.json()["decision"] == "DENIED"
    assert r.json()["reason"] == "LEASE_INVALID"


def test_validate_lease_unit_cases():
    now = _now()
    base = {"lease_id": "l1", "principal_id": "agent:muse",
            "capability": "ledger:read", "resource_scope": ["project:alpha:repo"],
            "issued_at": now - timedelta(hours=1),
            "expires_at": now + timedelta(hours=1),
            "issuer_id": "human:sean", "policy_version": "constitution-1.0",
            "approval_reference": "a1", "revoked": False}
    lease = CapabilityLease(**base)
    assert validate_lease(lease, "agent:muse", "ledger:read", "project:alpha:repo", now)
    assert not validate_lease(lease, "agent:ralph", "ledger:read", "project:alpha:repo", now)
    assert not validate_lease(lease, "agent:muse", "ledger:append", "project:alpha:repo", now)
    assert not validate_lease(lease, "agent:muse", "ledger:read", "project:beta:repo", now)
    assert not validate_lease(lease, "agent:muse", "ledger:read", "project:alpha:repo",
                              now + timedelta(hours=2))
    assert not validate_lease(lease.model_copy(update={"revoked": True}),
                              "agent:muse", "ledger:read", "project:alpha:repo", now)
    # Wildcard scope works only with the explicit prefix form.
    wild = CapabilityLease(**{**base, "resource_scope": ["project:alpha:*"]})
    assert validate_lease(wild, "agent:muse", "ledger:read", "project:alpha:repo", now)
    assert not validate_lease(wild, "agent:muse", "ledger:read", "project:beta:repo", now)
    assert validate_scope_entry("project:alpha:*") is True
    assert validate_scope_entry("*") is False


# -- delegation ------------------------------------------------------------

def test_delegation_restrictions():
    now = _now()
    lease = CapabilityLease(
        lease_id="l1", principal_id="agent:muse", capability="ledger:read",
        resource_scope=["project:alpha:repo", "project:alpha:docs"],
        issued_at=now - timedelta(hours=1),
        expires_at=now + timedelta(hours=1),
        issuer_id="human:sean", policy_version="constitution-1.0",
        approval_reference="a1")
    principals = {"agent:muse", "agent:ralph", "human:sean"}
    # Not delegable by default.
    assert delegate_lease(lease, "agent:ralph", "ledger:read",
                          ["project:alpha:repo"], now + timedelta(minutes=30),
                          False, "l2", principals)["reason"] == "DELEGATION_NOT_PERMITTED"
    # Valid subset delegation.
    ok = delegate_lease(lease, "agent:ralph", "ledger:read",
                        ["project:alpha:repo"], now + timedelta(minutes=30),
                        True, "l2", principals)
    assert ok["status"] == "APPROVED"
    assert ok["lease"].principal_id == "agent:ralph"
    # Scope escalation rejected.
    assert delegate_lease(lease, "agent:ralph", "ledger:read",
                          ["project:beta:repo"], now + timedelta(minutes=30),
                          True, "l3", principals)["reason"] == "DELEGATION_ESCALATION"
    # Capability escalation rejected.
    assert delegate_lease(lease, "agent:ralph", "ledger:append",
                          ["project:alpha:repo"], now + timedelta(minutes=30),
                          True, "l4", principals)["reason"] == "DELEGATION_ESCALATION"
    # Expiry extension rejected.
    assert delegate_lease(lease, "agent:ralph", "ledger:read",
                          ["project:alpha:repo"], now + timedelta(hours=2),
                          True, "l5", principals)["reason"] == "DELEGATION_ESCALATION"
    # Unknown delegatee rejected.
    assert delegate_lease(lease, "agent:ghost", "ledger:read",
                          ["project:alpha:repo"], now + timedelta(minutes=30),
                          True, "l6", principals)["reason"] == "UNKNOWN_PRINCIPAL"


# -- human approval enforcement -------------------------------------------

def test_agent_approval_is_not_human_approval(client):
    ap = _approval(client, AGENT_KEY)
    r = client.post("/api/v1/governance/approve", headers=AGENT_KEY,
                    json={"approval_id": ap["approval_id"]})
    assert r.status_code == 403
    assert r.json()["detail"] == "AGENT_APPROVAL_NOT_HUMAN"
    # The approval is still pending; a human can still approve it.
    r = client.post("/api/v1/governance/approve", headers=HUMAN_KEY,
                    json={"approval_id": ap["approval_id"]})
    assert r.status_code == 200
    assert r.json()["status"] == "APPROVED"


def test_protected_capability_held_without_human_approval(client):
    lease = _lease_for(client, capability="security:remediate")
    # No approval reference: HELD, never approved.
    r = _evaluate(client, AGENT_KEY, capability="security:remediate",
                  lease_id=lease["lease_id"])
    assert r.json()["decision"] == "HOLD"
    assert r.json()["reason"] == "HUMAN_APPROVAL_REQUIRED"
    # With a bogus approval reference: DENIED.
    r = _evaluate(client, AGENT_KEY, capability="security:remediate",
                  lease_id=lease["lease_id"], approval_reference="nope")
    assert r.json()["decision"] == "DENIED"


def test_unauthorized_capability_grant_denied(client):
    # Ralph has no lease and no approval for a protected capability.
    r = _evaluate(client, RALPH_KEY, principal_id="agent:ralph",
                  capability="system:deploy", resource="project:alpha:prod")
    assert r.json()["decision"] in ("DENIED", "HOLD")
    assert r.json()["decision"] != "APPROVED"


# -- self-amendment ---------------------------------------------------------

def test_self_amendment_rejection():
    agent = get_principal("agent:muse").model_dump()
    human = get_principal("human:sean").model_dump()
    # An agent may not propose an amendment to its own authority.
    r = propose_amendment(agent, "LAW 002", "new text", "human-ref-1")
    assert r["status"] == "DENIED"
    assert r["reason"] == "SELF_AMENDMENT_REJECTED"
    # LAW 000 is immutable even for a human.
    r = propose_amendment(human, "LAW 000", "new text", "human-ref-1")
    assert r["status"] == "DENIED"
    assert r["reason"] == "IMMUTABLE_LAW"
    # A mutable law still needs a human approval reference.
    r = propose_amendment(human, "LAW 002", "new text", None)
    assert r["status"] == "DENIED"
    assert r["reason"] == "MISSING_HUMAN_APPROVAL"
    # A proper human proposal is recorded as a proposal only.
    r = propose_amendment(human, "LAW 002", "Agents receive only the capabilities necessary.",
                          "human-ref-1")
    assert r["status"] == "PROPOSED"
    # Unknown law is rejected.
    r = propose_amendment(human, "LAW 999", "new text", "human-ref-1")
    assert r["status"] == "DENIED"
    assert r["reason"] == "UNKNOWN_LAW"


# -- synapse adapter (Integration 1) ------------------------------------

def test_synapse_adapter_is_integrated_client():
    # The Genesis stub is replaced by a real client in 1.1.0. Unit
    # behaviour of the client is covered in test_synapse_adapter.py;
    # here the integration point is checked: the app wires the real
    # adapter and the health endpoint reports it.
    adapter = SynapseAdapter()
    assert adapter.status == "INTEGRATED"
    assert adapter.base_url.startswith("http://127.0.0.1:")


# -- audit chain / integrity ------------------------------------------

def test_audit_chain_valid_and_tamper_detected(tmp_path):
    db_path = str(tmp_path / "audit.db")
    store = Store(db_path)
    store.append_audit("TEST_EVENT", "agent:muse", "subject-1", "evidence:1")
    store.append_audit("TEST_EVENT", "agent:muse", "subject-2", "evidence:2")
    assert store.verify_audit_chain()["valid"] is True
    assert store.verify_audit_chain()["verified_events"] == 2
    # Tamper with one record directly in SQLite.
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE audit_events SET event_hash='00' WHERE rowid=1")
    conn.commit()
    conn.close()
    assert Store(db_path).verify_audit_chain()["valid"] is False


def test_integrity_endpoint(client):
    _lease_for(client)
    r = client.get("/api/v1/governance/integrity", headers=AGENT_KEY)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "HEALTHY"
    assert body["audit_chain"]["valid"] is True
    assert body["synapse_adapter"] == "INTEGRATED"
    assert body["constitution"]["policy_version"] == "constitution-1.0"
