"""Integration 1 — SynapseAdapter unit tests (no live Synapse).

The adapter is exercised through httpx.MockTransport so every
outcome is deterministic: successful recording, duplicate
(idempotent) recording, unreachable Synapse, and evidence
verification (verified / hash-mismatched / absent). The expected
content hashes are computed here with an independent implementation
of the contract's canonical JSON rules — not with the adapter's own
helper — so a hash bug in the adapter would fail these tests.
"""
import hashlib
import json
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import httpx
import pytest

from sail.ledger.synapse_adapter import SynapseAdapter, content_hash

BASE_URL = "http://127.0.0.1:18080"


def _canonical(obj: dict) -> bytes:
    """Independent canonical JSON (contract §2 rules)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _event(event_id, payload, sequence=1, previous_hash="0" * 64):
    event = {"event_id": str(event_id), "event_type": "GOVERNANCE_DECISION",
             "source_id": "sail", "actor_id": "agent:muse",
             "timestamp": "2026-11-29T12:00:00+00:00", "sequence": sequence,
             "payload": payload, "previous_hash": previous_hash,
             "schema_version": "1.0"}
    hashed = {k: v for k, v in event.items()}
    event["event_hash"] = hashlib.sha256(_canonical(hashed)).hexdigest()
    return event


def _decision(decision_id=None, decision="APPROVED"):
    return {"decision_id": decision_id or str(uuid.uuid4()),
            "principal_id": "agent:muse", "capability": "ledger:read",
            "resource_scope": ["project:alpha:repo"], "decision": decision,
            "policy_version": "constitution-1.0",
            "evidence_references": ["evidence:test-1"],
            "verification_status": "VERIFIED", "proof_reference": None,
            "created_at": "2026-11-29T12:00:00+00:00"}


def _adapter(handler):
    transport = httpx.MockTransport(handler)
    # trust_env=False: the runtime's NO_PROXY list contains bracketed
    # IPv6 entries that httpx cannot parse as proxy patterns.
    client = httpx.Client(transport=transport, timeout=5.0, trust_env=False)
    return SynapseAdapter(base_url=BASE_URL, api_key="test-key", client=client)


def test_adapter_status_is_integrated():
    adapter = _adapter(lambda request: httpx.Response(404))
    assert adapter.status == "INTEGRATED"
    assert adapter.base_url == BASE_URL


def test_content_hash_matches_independent_canonical():
    event = _event(uuid.uuid4(), {"a": 1})
    assert content_hash(event) == event["event_hash"]
    tampered = dict(event, payload={"a": 2})
    assert content_hash(tampered) != event["event_hash"]


def test_record_decision_success_verifies_by_refetch():
    decision = _decision()
    stored = {}

    def handler(request):
        if request.method == "POST":
            body = json.loads(request.content)
            assert body["event_id"] == decision["decision_id"]
            assert body["event_type"] == "GOVERNANCE_DECISION"
            assert body["payload"]["decision"] == "APPROVED"
            assert body["payload"]["contract_version"] == "1.0"
            assert body["payload"]["payload_schema"] == "governance.decision/1.0"
            stored["event"] = _event(decision["decision_id"], body["payload"])
            return httpx.Response(200, json=stored["event"])
        if request.method == "GET":
            return httpx.Response(200, json=stored["event"])
        return httpx.Response(404)

    adapter = _adapter(handler)
    result = adapter.record_decision(decision, lease_id="lease-1",
                                     correlation_id=str(uuid.uuid4()))
    assert result["status"] == "RECORDED"
    assert result["synapse_recorded"] is True
    assert result["synapse_event_id"] == decision["decision_id"]
    assert result["synapse_evidence_status"] == "VERIFIED"


def test_record_decision_duplicate_is_idempotent():
    decision = _decision()
    event = _event(decision["decision_id"], {"decision": "APPROVED"})
    posts = {"count": 0}

    def handler(request):
        if request.method == "POST":
            posts["count"] += 1
            return httpx.Response(409, json={"detail": "duplicate event_id"})
        return httpx.Response(200, json=event)

    adapter = _adapter(handler)
    first = adapter.record_decision(decision, correlation_id=str(uuid.uuid4()))
    second = adapter.record_decision(decision, correlation_id=str(uuid.uuid4()))
    assert first["status"] == "RECORDED_DUPLICATE"
    assert second["status"] == "RECORDED_DUPLICATE"
    assert first["synapse_recorded"] is True
    assert second["synapse_recorded"] is True
    assert second["synapse_event_id"] == decision["decision_id"]
    assert posts["count"] == 2  # both attempts posted; Synapse deduplicated


def test_record_decision_unreachable_fails_closed():
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)

    adapter = _adapter(handler)
    result = adapter.record_decision(_decision(), correlation_id=str(uuid.uuid4()))
    assert result["status"] == "FAILED"
    assert result["synapse_recorded"] is False
    assert result["synapse_evidence_status"] == "UNKNOWN"
    assert result["reason"] == "SERVICE_UNAVAILABLE"


def test_record_decision_server_error_fails_closed():
    adapter = _adapter(lambda request: httpx.Response(500))
    result = adapter.record_decision(_decision(), correlation_id=str(uuid.uuid4()))
    assert result["synapse_recorded"] is False
    assert result["synapse_evidence_status"] == "UNKNOWN"


def test_verify_evidence_reference_verified():
    event = _event(uuid.uuid4(), {"decision": "APPROVED"})
    adapter = _adapter(lambda request: httpx.Response(200, json=event))
    checked = adapter.verify_evidence_reference(f"synapse:{event['event_id']}")
    assert checked["status"] == "VERIFIED"
    assert checked["event_id"] == event["event_id"]


def test_verify_evidence_reference_hash_mismatch_is_invalid():
    event = _event(uuid.uuid4(), {"decision": "APPROVED"})
    tampered = dict(event, payload={"decision": "DENIED"})
    adapter = _adapter(lambda request: httpx.Response(200, json=tampered))
    checked = adapter.verify_evidence_reference(f"synapse:{event['event_id']}")
    assert checked["status"] == "INVALID"
    assert checked["reason"] == "HASH_MISMATCH"


def test_verify_evidence_reference_absent_is_unknown():
    adapter = _adapter(lambda request: httpx.Response(404))
    checked = adapter.verify_evidence_reference(f"synapse:{uuid.uuid4()}")
    assert checked["status"] == "UNKNOWN"


def test_verify_evidence_reference_malformed_is_invalid():
    adapter = _adapter(lambda request: httpx.Response(200, json={}))
    assert adapter.verify_evidence_reference("synapse:not-a-uuid")["status"] == "INVALID"
    assert adapter.verify_evidence_reference("evidence:test-1")["status"] == "INVALID"


def test_verify_chain_reports_validity():
    adapter = _adapter(lambda request: httpx.Response(
        200, json={"valid": True, "verified_events": 3}))
    assert adapter.verify_chain()["valid"] is True
    assert adapter.verify_chain()["synapse_evidence_status"] == "VERIFIED"

    dead = _adapter(lambda request: (_ for _ in ()).throw(
        httpx.ConnectError("refused", request=request)))
    assert dead.verify_chain()["valid"] is None
    assert dead.verify_chain()["synapse_evidence_status"] == "UNKNOWN"
