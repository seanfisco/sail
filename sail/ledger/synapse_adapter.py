"""Synapse Ledger adapter — explicit UNINTEGRATED stub.

Synapse Ledger is being rebuilt separately. SAIL does NOT copy or
depend on its code, and does NOT claim a connection to it. This
adapter reports UNINTEGRATED on every call and fails closed: a
caller that needs Synapse recording gets a clear stub result and
must use SAIL's own append-only SQLite audit log instead (see
sail/db.py, audit records per CONTRACTS.md section 5).

When Synapse exists, this adapter is the single place to replace the
stub with a real read-only client — through this interface only.
"""
from __future__ import annotations

STATUS = "UNINTEGRATED"


class SynapseAdapter:
    """Stub adapter. No network, no import of Synapse code."""

    status = STATUS

    def record_event(self, event: dict) -> dict:
        return {"status": "UNINTEGRATED",
                "detail": "Synapse Ledger is not connected. "
                          "The event was recorded in SAIL's own audit log instead.",
                "event_recorded_in_synapse": False}

    def verify_chain(self) -> dict:
        return {"status": "UNINTEGRATED", "valid": None,
                "detail": "No Synapse Ledger is connected to verify."}
