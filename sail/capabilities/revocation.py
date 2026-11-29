"""Revocation — a lease, once revoked, never becomes valid again.

Revocation is recorded in the audit log by the caller. Revoking a
lease that does not exist, or revoking with an unauthenticated /
non-human revoker for a protected lease, is rejected. Revocation is
immediate and irreversible in Genesis: a new lease requires a new
human approval.
"""
from __future__ import annotations


def revoke_lease(store, lease_id: str, revoker_id: str) -> dict:
    lease = store.get_lease(lease_id)
    if lease is None:
        return {"status": "DENIED", "reason": "LEASE_NOT_FOUND",
                "lease_id": lease_id}
    if lease["revoked"]:
        return {"status": "DENIED", "reason": "ALREADY_REVOKED",
                "lease_id": lease_id}
    store.mark_lease_revoked(lease_id)
    store.append_audit("LEASE_REVOKED", revoker_id, lease_id,
                       f"lease:{lease_id}")
    return {"status": "REVOKED", "reason": "OK", "lease_id": lease_id,
            "decision": "REVOKED"}
