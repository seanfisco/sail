"""Capability leases — CONTRACTS.md section 4, exactly.

Lease shape:
  lease_id, principal_id, capability, resource_scope, issued_at,
  expires_at, issuer_id, policy_version, approval_reference,
  revoked (default False).

Valid only if: not revoked, principal matches, capability matches,
now < expires_at, resource in resource_scope.

Wildcard semantics (explicit and documented): a resource_scope entry
ending in ":*" matches any resource with that prefix, e.g.
"project:alpha:*" matches "project:alpha:repo". A bare "*" is never
granted and is rejected at lease creation.
"""
from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class CapabilityLease(BaseModel):
    lease_id: str
    principal_id: str
    capability: str
    resource_scope: list[str]
    issued_at: datetime
    expires_at: datetime
    issuer_id: str
    policy_version: str
    approval_reference: str
    revoked: bool = False


def _resource_in_scope(resource: str, scope: list[str]) -> bool:
    for entry in scope:
        if entry == resource:
            return True
        if entry.endswith(":*") and resource.startswith(entry[:-1]):
            return True
    return False


def validate_lease(lease: CapabilityLease, principal: str, capability: str,
                   resource: str, now: datetime) -> bool:
    if lease.revoked:
        return False
    if lease.principal_id != principal:
        return False
    if lease.capability != capability:
        return False
    if now >= lease.expires_at:
        return False
    if not _resource_in_scope(resource, lease.resource_scope):
        return False
    return True


def validate_scope_entry(entry: str) -> bool:
    """A bare '*' wildcard is never a valid scope entry."""
    return entry != "*" and bool(entry.strip())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
