"""Integration 1 — live Synapse ↔ SAIL tests over HTTP.

Both services are started as real subprocesses (uvicorn) with
temporary SQLite databases, exercised over HTTP, then stopped:
  Synapse Ledger  on 127.0.0.1:18080
  SAIL (Synapse)  on 127.0.0.1:18082
  SAIL (no Synapse, dead URL) on 127.0.0.1:18083

Scenarios (Integration Contract §5, §6, §8):
  - an APPROVED SAIL decision appears as a verifiable Synapse event
  - a DENIED decision is recorded too
  - Synapse unreachable: SAIL reports synapse_recorded=false and
    UNKNOWN, still decides, never crashes
  - cited-but-absent Synapse evidence cannot support approval
  - tampered Synapse evidence is INVALID and cannot support approval
  - idempotent re-submission creates no duplicate Synapse event

Content hashes are recomputed here with an independent
implementation of the contract's canonical JSON rules.
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sail.evidence.proof import create_proof

ROOT = Path(__file__).resolve().parents[2]
SAIL_DIR = ROOT / "sail"
SYNAPSE_DIR = ROOT / "synapse-ledger"

SYNAPSE_PORT = 18080
SAIL_PORT = 18082
SAIL_DEAD_PORT = 18083
SYNAPSE_URL = f"http://127.0.0.1:{SYNAPSE_PORT}"
SAIL_URL = f"http://127.0.0.1:{SAIL_PORT}"
SAIL_DEAD_URL = f"http://127.0.0.1:{SAIL_DEAD_PORT}"
SYNAPSE_KEY = "int-test-synapse-key"

HUMAN_KEY = {"X-Api-Key": "sail-dev-human-sean"}
AGENT_KEY = {"X-Api-Key": "sail-dev-agent-muse"}
SYNAPSE_HEADERS = {"X-Api-Key": SYNAPSE_KEY}


def _canonical(obj: dict) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _content_hash(event: dict) -> str:
    hashed = {k: v for k, v in event.items() if k != "event_hash"}
    return hashlib.sha256(_canonical(hashed)).hexdigest()


def _client():
    return httpx.Client(timeout=10.0, trust_env=False)


def _wait_up(url: str, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    last_error = None
    while time.time() < deadline:
        try:
            with _client() as client:
                if client.get(url).status_code == 200:
                    return
        except httpx.HTTPError as exc:
            last_error = exc
        time.sleep(0.2)
    raise RuntimeError(f"server at {url} did not come up: {last_error}")


def _start(cmd, cwd, env, log_path):
    log = open(log_path, "wb")
    proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    return proc, log


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("integration1")
    env_base = dict(os.environ)
    synapse_env = dict(env_base, SYNAPSE_DB_PATH=str(tmp / "synapse.db"),
                       SYNAPSE_API_KEY=SYNAPSE_KEY)
    sail_env = dict(env_base, SAIL_DB_PATH=str(tmp / "sail.db"),
                    SYNAPSE_BASE_URL=SYNAPSE_URL, SYNAPSE_API_KEY=SYNAPSE_KEY)
    sail_dead_env = dict(env_base, SAIL_DB_PATH=str(tmp / "sail-dead.db"),
                         SYNAPSE_BASE_URL="http://127.0.0.1:18099",
                         SYNAPSE_API_KEY=SYNAPSE_KEY)
    procs = []
    try:
        syn, syn_log = _start(
            [str(SYNAPSE_DIR / ".venv" / "bin" / "python"), "-m", "uvicorn",
             "main:app", "--host", "127.0.0.1", "--port", str(SYNAPSE_PORT)],
            SYNAPSE_DIR, synapse_env, tmp / "synapse.log")
        procs.append((syn, syn_log))
        _wait_up(f"{SYNAPSE_URL}/api/v1/ledger/health")
        sail, sail_log = _start(
            [str(SAIL_DIR / ".venv" / "bin" / "python"), "-m", "uvicorn",
             "sail.main:app", "--host", "127.0.0.1", "--port", str(SAIL_PORT)],
            SAIL_DIR, sail_env, tmp / "sail.log")
        procs.append((sail, sail_log))
        _wait_up(f"{SAIL_URL}/api/v1/governance/health")
        dead, dead_log = _start(
            [str(SAIL_DIR / ".venv" / "bin" / "python"), "-m", "uvicorn",
             "sail.main:app", "--host", "127.0.0.1", "--port", str(SAIL_DEAD_PORT)],
            SAIL_DIR, sail_dead_env, tmp / "sail-dead.log")
        procs.append((dead, dead_log))
        _wait_up(f"{SAIL_DEAD_URL}/api/v1/governance/health")
        yield {"tmp": tmp, "synapse_db": str(tmp / "synapse.db")}
    finally:
        for proc, log in procs:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            log.close()


def _now():
    return datetime.now(timezone.utc)


def _proof(principal_id, capability, resource):
    fp = {"principal_id": principal_id, "capability": capability,
          "resource": resource, "policy_version": "constitution-1.0"}
    return create_proof(fp)


def _lease_for(base_url, headers=HUMAN_KEY, **kw):
    with _client() as client:
        scope = kw.get("scope", ["project:alpha:repo"])
        expires = (_now() + timedelta(hours=kw.get("hours", 1))).isoformat()
        r = client.post(f"{base_url}/api/v1/governance/approvals", headers=AGENT_KEY, json={
            "principal_id": kw.get("principal_id", "agent:muse"),
            "capability": kw.get("capability", "ledger:read"),
            "resource_scope": scope, "reason": "integration test",
            "policy_reference": "constitution-1.0",
            "evidence_references": ["evidence:test-1"], "expires_at": expires})
        assert r.status_code == 200, r.text
        approval_id = r.json()["approval_id"]
        r = client.post(f"{base_url}/api/v1/governance/approve", headers=headers,
                        json={"approval_id": approval_id})
        assert r.status_code == 200, r.text
        return r.json()["lease"]


def _evaluate(base_url, headers, principal_id="agent:muse",
              capability="ledger:read", resource="project:alpha:repo",
              lease_id=None, evidence=None, correlation_id=None):
    body = {"principal_id": principal_id, "capability": capability,
            "resource": resource,
            "evidence_references": evidence if evidence is not None else ["evidence:test-1"],
            "proof_reference": _proof(principal_id, capability, resource)}
    if lease_id:
        body["lease_id"] = lease_id
    if correlation_id:
        body["correlation_id"] = correlation_id
    with _client() as client:
        r = client.post(f"{base_url}/api/v1/governance/evaluate",
                        headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _synapse_events(event_type=None):
    params = {}
    if event_type:
        params["event_type"] = event_type
    with _client() as client:
        r = client.get(f"{SYNAPSE_URL}/api/v1/ledger/events",
                       headers=SYNAPSE_HEADERS, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_approved_decision_recorded_and_verifiable(live):
    lease = _lease_for(SAIL_URL)
    correlation = str(uuid.uuid4())
    result = _evaluate(SAIL_URL, AGENT_KEY, lease_id=lease["lease_id"],
                       correlation_id=correlation)
    assert result["decision"] == "APPROVED"
    assert result["synapse_recorded"] is True
    assert result["synapse_event_id"] == result["decision_id"]
    assert result["synapse_evidence_status"] == "VERIFIED"
    assert result["correlation_id"] == correlation
    # The Synapse event carries the full decision and verifies.
    with _client() as client:
        r = client.get(f"{SYNAPSE_URL}/api/v1/ledger/events/{result['decision_id']}",
                       headers=SYNAPSE_HEADERS)
    assert r.status_code == 200, r.text
    event = r.json()
    assert event["event_type"] == "GOVERNANCE_DECISION"
    assert event["payload"]["decision_id"] == result["decision_id"]
    assert event["payload"]["decision"] == "APPROVED"
    assert event["payload"]["lease_id"] == lease["lease_id"]
    assert event["payload"]["correlation_id"] == correlation
    assert event["payload"]["policy_version"] == "constitution-1.0"
    assert _content_hash(event) == event["event_hash"]
    with _client() as client:
        verify = client.get(f"{SYNAPSE_URL}/api/v1/ledger/verify",
                            headers=SYNAPSE_HEADERS).json()
    assert verify["valid"] is True


def test_denied_decision_is_recorded_too(live):
    # No lease covers project:beta:repo (the earlier lease is scoped
    # to project:alpha:repo), so this evaluate is DENIED — and the
    # denial is still recorded in Synapse.
    result = _evaluate(SAIL_URL, AGENT_KEY, resource="project:beta:repo")
    assert result["decision"] == "DENIED"
    assert result["synapse_recorded"] is True
    assert result["synapse_evidence_status"] == "VERIFIED"
    events = _synapse_events("GOVERNANCE_DECISION")
    match = [e for e in events if e["event_id"] == result["decision_id"]]
    assert len(match) == 1
    assert match[0]["payload"]["decision"] == "DENIED"


def test_synapse_unreachable_fails_closed(live):
    lease = _lease_for(SAIL_DEAD_URL)
    result = _evaluate(SAIL_DEAD_URL, AGENT_KEY, lease_id=lease["lease_id"])
    # SAIL still decides (it stays operable); it reports honestly that
    # Synapse did not record the decision.
    assert result["decision"] == "APPROVED"
    assert result["synapse_recorded"] is False
    assert result["synapse_evidence_status"] == "UNKNOWN"
    assert result["synapse_error"] == "SERVICE_UNAVAILABLE"
    # The decision is still in SAIL's own audit log / decisions list.
    with _client() as client:
        decisions = client.get(f"{SAIL_DEAD_URL}/api/v1/governance/decisions",
                               headers=AGENT_KEY).json()["decisions"]
    assert any(d["decision_id"] == result["decision_id"] for d in decisions)


def test_absent_synapse_evidence_cannot_support_approval(live):
    lease = _lease_for(SAIL_URL)
    missing = f"synapse:{uuid.uuid4()}"
    result = _evaluate(SAIL_URL, AGENT_KEY, lease_id=lease["lease_id"],
                       evidence=[missing])
    assert result["decision"] == "DENIED"
    assert result["reason"] == "EVIDENCE_UNKNOWN"
    assert result["verification_status"] == "UNKNOWN"
    assert result["synapse_recorded"] is True  # the denial itself is recorded


def test_tampered_synapse_evidence_is_invalid(live):
    # Append a genuine event, then tamper with its stored payload.
    with _client() as client:
        r = client.post(f"{SYNAPSE_URL}/api/v1/ledger/events",
                        headers=SYNAPSE_HEADERS,
                        json={"event_type": "NOTE", "source_id": "test",
                              "actor_id": "agent:muse",
                              "payload": {"text": "genuine"}})
    assert r.status_code == 200, r.text
    event_id = r.json()["event_id"]
    conn = sqlite3.connect(live["synapse_db"])
    conn.execute("UPDATE ledger_events SET payload=? WHERE event_id=?",
                 (json.dumps({"text": "tampered"}), event_id))
    conn.commit()
    conn.close()
    lease = _lease_for(SAIL_URL)
    result = _evaluate(SAIL_URL, AGENT_KEY, lease_id=lease["lease_id"],
                       evidence=[f"synapse:{event_id}"])
    assert result["decision"] == "DENIED"
    assert result["reason"] == "EVIDENCE_INVALID"
    assert result["verification_status"] == "INVALID"


def test_idempotent_resubmission_creates_no_duplicate(live):
    from sail.ledger.synapse_adapter import SynapseAdapter

    decision = {"decision_id": str(uuid.uuid4()),
                "principal_id": "agent:muse", "capability": "ledger:read",
                "resource_scope": ["project:alpha:repo"], "decision": "APPROVED",
                "policy_version": "constitution-1.0",
                "evidence_references": ["evidence:test-1"],
                "verification_status": "VERIFIED", "proof_reference": None,
                "created_at": _now().isoformat()}
    adapter = SynapseAdapter(base_url=SYNAPSE_URL, api_key=SYNAPSE_KEY)
    try:
        first = adapter.record_decision(decision, correlation_id=str(uuid.uuid4()))
        second = adapter.record_decision(decision, correlation_id=str(uuid.uuid4()))
    finally:
        adapter.close()
    assert first["synapse_recorded"] is True
    assert second["synapse_recorded"] is True
    assert second["status"] == "RECORDED_DUPLICATE"
    assert second["synapse_event_id"] == decision["decision_id"]
    events = _synapse_events("GOVERNANCE_DECISION")
    match = [e for e in events if e["event_id"] == decision["decision_id"]]
    assert len(match) == 1
    # The same holds at the raw append API: a repeated event_id is 409.
    with _client() as client:
        r = client.post(f"{SYNAPSE_URL}/api/v1/ledger/events",
                        headers=SYNAPSE_HEADERS,
                        json={"event_id": decision["decision_id"],
                              "event_type": "GOVERNANCE_DECISION",
                              "source_id": "sail", "actor_id": "agent:muse",
                              "payload": match[0]["payload"]})
    assert r.status_code == 409
    events = _synapse_events("GOVERNANCE_DECISION")
    assert len([e for e in events if e["event_id"] == decision["decision_id"]]) == 1
