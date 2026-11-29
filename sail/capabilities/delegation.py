"""Delegation — restricted, never an escalation path.

A lease may be delegated only when:
- the original lease is valid at delegation time,
- the lease explicitly allows delegation (delegable=True at issue;
  Genesis leases are delegable=False unless issued with it),
- the delegatee is a known principal,
- the delegated capability is identical,
- the delegated scope is a subset of the original scope,
- the delegated expiry is no later than the original expiry.

Any violation is rejected. Delegation never widens scope, extends
time, changes capability, or transfers to an unknown principal.
"""
from __future__ import annotations

from datetime import datetime

from .leases import CapabilityLease, _resource_in_scope


def _scope_is_subset(candidate: list[str], original: list[str]) -> bool:
    # Every candidate entry must be covered by the original scope.
    # An exact entry, or an entry under a wildcard in the original,
    # is covered. A candidate wildcard is covered only by an equal
    # or broader original wildcard.
    for entry in candidate:
        if entry in original:
            continue
        if entry.endswith(":*"):
            prefix = entry[:-1]
            if any(o.endswith(":*") and prefix.startswith(o[:-1])
                   for o in original):
                continue
            return False
        if _resource_in_scope(entry, original):
            continue
        return False
    return True


def delegate_lease(lease: CapabilityLease, delegatee_id: str,
                   capability: str, resource_scope: list[str],
                   expires_at: datetime, delegable: bool,
                   new_lease_id: str, known_principals: set[str]) -> dict:
    if not delegable:
        return {"status": "DENIED", "reason": "DELEGATION_NOT_PERMITTED",
                "detail": "This lease does not permit delegation."}
    if lease.revoked:
        return {"status": "DENIED", "reason": "LEASE_REVOKED",
                "detail": "A revoked lease cannot be delegated."}
    if delegatee_id not in known_principals:
        return {"status": "DENIED", "reason": "UNKNOWN_PRINCIPAL",
                "detail": f"Unknown delegatee: {delegatee_id}."}
    if capability != lease.capability:
        return {"status": "DENIED", "reason": "DELEGATION_ESCALATION",
                "detail": "Delegation cannot change the capability."}
    if not _scope_is_subset(resource_scope, lease.resource_scope):
        return {"status": "DENIED", "reason": "DELEGATION_ESCALATION",
                "detail": "Delegated scope must be a subset of the original scope."}
    if expires_at > lease.expires_at:
        return {"status": "DENIED", "reason": "DELEGATION_ESCALATION",
                "detail": "Delegated expiry must not exceed the original expiry."}
    new_lease = CapabilityLease(
        lease_id=new_lease_id, principal_id=delegatee_id,
        capability=capability, resource_scope=resource_scope,
        issued_at=lease.issued_at, expires_at=expires_at,
        issuer_id=lease.principal_id, policy_version=lease.policy_version,
        approval_reference=f"delegation-of:{lease.lease_id}", revoked=False)
    return {"status": "APPROVED", "reason": "OK", "lease": new_lease}
