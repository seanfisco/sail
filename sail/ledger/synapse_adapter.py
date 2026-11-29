"""Synapse Ledger adapter — real HTTP client (Integration 1, v1.1.0).

SAIL records every governance decision in Synapse Ledger and can
cite Synapse events as evidence. This adapter is the single place
where SAIL talks to Synapse; no other SAIL module imports Synapse
code or makes Synapse HTTP calls.

Contract: Integration Contract v1.0.
- Transport: HTTP JSON to SYNAPSE_BASE_URL (default
  http://127.0.0.1:8000), authenticated with the Synapse API key
  from SYNAPSE_API_KEY (default the Synapse dev placeholder
  "synapse-local-only-change-me" — env-overridable, rotate before
  any non-local use). No credential ever travels in a payload.
- Envelope (§2): the append request carries event_id as the
  idempotency key, and the payload carries contract_version,
  payload_schema ("governance.decision/1.0"), message_id and
  correlation_id. message_id is unique per attempt; the
  idempotency key (the decision id) is what deduplicates.
- Evidence (§3): verify_evidence_reference fetches a Synapse event
  by id and recomputes its SHA-256 content hash from the contract's
  canonical JSON rules (implemented here from the contract text,
  not copied from Synapse). VERIFIED only when the event exists and
  the hash recomputes; INVALID on a hash mismatch or a malformed
  reference; UNKNOWN when the event is absent or Synapse cannot be
  reached.
- Errors (§6): failures are reported, never raised to the caller.
  Retryable errors (connection failure, timeout, 503/504) are
  retried at most 3 attempts with backoff, reusing the same
  idempotency key. A 409 means the event is already recorded:
  the adapter re-fetches it and reports the original recording.
  Nothing here grants execution authority: record-only.

When Synapse cannot be reached the adapter reports
synapse_recorded=False with synapse_evidence_status UNKNOWN, and
SAIL records the failure in its own audit log instead. SAIL never
claims a decision is recorded in Synapse when it is not.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import uuid

import httpx

CONTRACT_VERSION = "1.0"
ENVELOPE_VERSION = "1.0"
DECISION_SCHEMA = "governance.decision/1.0"
STATUS = "INTEGRATED"

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
DEFAULT_API_KEY = "synapse-local-only-change-me"  # dev placeholder only

TIMEOUT_SECONDS = 5.0
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 0.1
RETRYABLE_STATUSES = {503, 504}


def _canonical_bytes(obj: dict) -> bytes:
    """Canonical JSON per Integration Contract §2 / CONTRACTS.md §2."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def content_hash(event: dict) -> str:
    """SHA-256 of the canonical bytes of an event dict, excluding event_hash."""
    hashed = {k: v for k, v in event.items() if k != "event_hash"}
    return hashlib.sha256(_canonical_bytes(hashed)).hexdigest()


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, AttributeError, TypeError):
        return False


class SynapseAdapter:
    """Real Synapse client. Synchronous; the decision engine is sync."""

    status = STATUS

    def __init__(self, base_url: str | None = None,
                 api_key: str | None = None,
                 client: httpx.Client | None = None,
                 timeout: float = TIMEOUT_SECONDS,
                 max_attempts: int = MAX_ATTEMPTS,
                 backoff_base: float = BACKOFF_BASE_SECONDS):
        self.base_url = (base_url or os.environ.get("SYNAPSE_BASE_URL")
                         or DEFAULT_BASE_URL).rstrip("/")
        self.api_key = (api_key or os.environ.get("SYNAPSE_API_KEY")
                        or DEFAULT_API_KEY)
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.backoff_base = backoff_base
        # trust_env=False: the runtime's NO_PROXY list contains
        # bracketed IPv6 entries that httpx cannot parse as proxy
        # patterns, and this client only ever talks to a local
        # Synapse URL anyway — it must never go through an egress
        # proxy.
        self._client = client or httpx.Client(timeout=timeout, trust_env=False)
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    # -- low-level ------------------------------------------------------
    def _headers(self) -> dict:
        return {"X-Api-Key": self.api_key, "Content-Type": "application/json"}

    def _request_with_retries(self, method: str, path: str,
                              json_body: dict | None = None):
        """Return (response, error_code).

        response is an httpx.Response on any HTTP answer, else None.
        error_code is None on an HTTP answer, else a §6 code:
        SERVICE_UNAVAILABLE (connection failure) or TIMEOUT.
        Retries (max MAX_ATTEMPTS, backoff) apply only to retryable
        failures; a retry of a write reuses the caller's body, whose
        event_id is the idempotency key.
        """
        last_error = "SERVICE_UNAVAILABLE"
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self._client.request(
                    method, self.base_url + path,
                    headers=self._headers(), json=json_body)
            except httpx.ConnectError:
                last_error = "SERVICE_UNAVAILABLE"
            except httpx.TimeoutException:
                last_error = "TIMEOUT"
            except httpx.HTTPError:
                last_error = "SERVICE_UNAVAILABLE"
            else:
                if response.status_code in RETRYABLE_STATUSES and attempt < self.max_attempts:
                    time.sleep(self.backoff_base * (2 ** (attempt - 1)))
                    continue
                return response, None
            if attempt < self.max_attempts:
                time.sleep(self.backoff_base * (2 ** (attempt - 1)))
        return None, last_error

    # -- reads ----------------------------------------------------------
    def fetch_event(self, event_id: str) -> dict | None:
        """Fetch one Synapse event by id, or None when absent/unreachable."""
        response, _ = self._request_with_retries(
            "GET", f"/api/v1/ledger/events/{event_id}")
        if response is None or response.status_code != 200:
            return None
        try:
            event = response.json()
        except ValueError:
            return None
        return event if isinstance(event, dict) else None

    def verify_chain(self) -> dict:
        response, error_code = self._request_with_retries(
            "GET", "/api/v1/ledger/verify")
        if response is None:
            return {"status": "INTEGRATED", "valid": None,
                    "synapse_evidence_status": "UNKNOWN",
                    "reason": error_code}
        if response.status_code != 200:
            return {"status": "INTEGRATED", "valid": None,
                    "synapse_evidence_status": "UNKNOWN",
                    "reason": f"HTTP_{response.status_code}"}
        try:
            body = response.json()
        except ValueError:
            return {"status": "INTEGRATED", "valid": None,
                    "synapse_evidence_status": "UNKNOWN",
                    "reason": "INVALID_RESPONSE"}
        return {"status": "INTEGRATED", "valid": bool(body.get("valid")),
                "synapse_evidence_status": "VERIFIED" if body.get("valid") else "INVALID",
                "verified_events": body.get("verified_events")}

    # -- evidence -------------------------------------------------------
    def verify_evidence_reference(self, reference: str) -> dict:
        """Verify one evidence reference.

        Only "synapse:<event_id>" references are verifiable here.
        Returns {"status": VERIFIED|INVALID|UNKNOWN, "event_id", "reason"}.
        """
        if not isinstance(reference, str) or not reference.startswith("synapse:"):
            return {"status": "INVALID", "event_id": None,
                    "reason": "MALFORMED_REFERENCE"}
        event_id = reference[len("synapse:"):]
        if not _is_uuid(event_id):
            return {"status": "INVALID", "event_id": event_id,
                    "reason": "MALFORMED_EVENT_ID"}
        event = self.fetch_event(event_id)
        if event is None:
            # Absent or unreachable: UNKNOWN, never a guess. The caller
            # distinguishes absent from unreachable only by retrying a
            # read; both fail closed the same way.
            return {"status": "UNKNOWN", "event_id": event_id,
                    "reason": "EVENT_NOT_FOUND_OR_UNREACHABLE"}
        stored_hash = event.get("event_hash")
        if not isinstance(stored_hash, str):
            return {"status": "INVALID", "event_id": event_id,
                    "reason": "MISSING_EVENT_HASH"}
        if content_hash(event) != stored_hash:
            return {"status": "INVALID", "event_id": event_id,
                    "reason": "HASH_MISMATCH"}
        return {"status": "VERIFIED", "event_id": event_id, "reason": "OK"}

    # -- recording ------------------------------------------------------
    def record_decision(self, decision: dict, lease_id: str | None = None,
                        correlation_id: str | None = None) -> dict:
        """Append one GOVERNANCE_DECISION event for a SAIL decision.

        The Synapse event_id is the decision_id, so a re-submission
        of the same decision is idempotent (Synapse returns 409 for
        the duplicate, which this method resolves by re-fetching).
        Returns a result dict that always carries synapse_recorded
        (bool) and synapse_evidence_status (VERIFIED/INVALID/UNKNOWN).
        Never raises for Synapse failures.
        """
        decision_id = decision.get("decision_id")
        if not decision_id:
            return {"status": "FAILED", "synapse_recorded": False,
                    "synapse_event_id": None,
                    "synapse_evidence_status": "UNKNOWN",
                    "reason": "MISSING_DECISION_ID"}
        correlation = correlation_id or str(uuid.uuid4())
        payload = {
            "decision_id": decision_id,
            "principal_id": decision.get("principal_id"),
            "capability": decision.get("capability"),
            "resource_scope": list(decision.get("resource_scope") or []),
            "decision": decision.get("decision"),
            "policy_version": decision.get("policy_version"),
            "evidence_references": list(decision.get("evidence_references") or []),
            "verification_status": decision.get("verification_status"),
            "proof_reference": decision.get("proof_reference"),
            "lease_id": lease_id,
            "correlation_id": correlation,
            "contract_version": CONTRACT_VERSION,
            "payload_schema": DECISION_SCHEMA,
            "message_id": str(uuid.uuid4()),
        }
        body = {"event_id": decision_id, "event_type": "GOVERNANCE_DECISION",
                "source_id": "sail", "actor_id": decision.get("principal_id"),
                "payload": payload}
        response, error_code = self._request_with_retries(
            "POST", "/api/v1/ledger/events", json_body=body)
        if response is None:
            return {"status": "FAILED", "synapse_recorded": False,
                    "synapse_event_id": None,
                    "synapse_evidence_status": "UNKNOWN",
                    "reason": error_code, "correlation_id": correlation}
        if response.status_code == 200:
            return self._confirm_recorded(decision_id, correlation)
        if response.status_code == 409:
            # Already recorded under this idempotency key: resolve by
            # re-fetching the original event instead of duplicating.
            return self._confirm_recorded(decision_id, correlation,
                                          duplicate=True)
        return {"status": "FAILED", "synapse_recorded": False,
                "synapse_event_id": None,
                "synapse_evidence_status": "UNKNOWN",
                "reason": f"HTTP_{response.status_code}",
                "correlation_id": correlation}

    def _confirm_recorded(self, event_id: str, correlation_id: str,
                          duplicate: bool = False) -> dict:
        """Re-fetch the event and verify its hash before claiming it recorded."""
        event = self.fetch_event(event_id)
        if event is None:
            return {"status": "UNCONFIRMED", "synapse_recorded": False,
                    "synapse_event_id": event_id,
                    "synapse_evidence_status": "UNKNOWN",
                    "reason": "EVENT_NOT_CONFIRMED",
                    "correlation_id": correlation_id}
        if event.get("event_hash") and content_hash(event) == event["event_hash"]:
            return {"status": "RECORDED_DUPLICATE" if duplicate else "RECORDED",
                    "synapse_recorded": True, "synapse_event_id": event_id,
                    "synapse_evidence_status": "VERIFIED",
                    "reason": "OK", "correlation_id": correlation_id}
        return {"status": "FAILED", "synapse_recorded": False,
                "synapse_event_id": event_id,
                "synapse_evidence_status": "INVALID",
                "reason": "HASH_MISMATCH", "correlation_id": correlation_id}
