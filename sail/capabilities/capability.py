"""Capabilities — the known capability catalogue.

A capability is a named, scoped permission. Unknown capabilities are
never granted: evaluating an unknown capability fails closed with
DENIED. Protected capabilities require human approval in addition to
a valid lease.
"""
from __future__ import annotations

from pydantic import BaseModel


class Capability(BaseModel):
    name: str
    description: str
    requires_evidence: bool = True
    requires_human_approval: bool = False
    requires_lease: bool = True
    protected: bool = False


CAPABILITIES: dict[str, Capability] = {
    "ledger:read": Capability(
        name="ledger:read",
        description="Read ledger events and integrity reports.",
        requires_evidence=True, requires_human_approval=False,
        requires_lease=True),
    "ledger:append": Capability(
        name="ledger:append",
        description="Append an event to the ledger.",
        requires_evidence=True, requires_human_approval=False,
        requires_lease=True),
    "build:execute": Capability(
        name="build:execute",
        description="Execute a sandboxed software build.",
        requires_evidence=True, requires_human_approval=False,
        requires_lease=True),
    "security:remediate": Capability(
        name="security:remediate",
        description="Execute an approved security remediation.",
        requires_evidence=True, requires_human_approval=True,
        requires_lease=True, protected=True),
    "memory:write": Capability(
        name="memory:write",
        description="Write a memory record.",
        requires_evidence=True, requires_human_approval=False,
        requires_lease=True),
    "system:deploy": Capability(
        name="system:deploy",
        description="Deploy a system to a protected environment.",
        requires_evidence=True, requires_human_approval=True,
        requires_lease=True, protected=True),
    "governance:amend": Capability(
        name="governance:amend",
        description="Propose a constitutional amendment.",
        requires_evidence=True, requires_human_approval=True,
        requires_lease=False, protected=True),
}


def get_capability(name: str) -> Capability | None:
    return CAPABILITIES.get(name)
