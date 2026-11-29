"""Identity — principals, per CONTRACTS.md section 1.

principal_id is unique, e.g. 'agent:muse' or 'human:sean'.
principal_type is 'human' | 'agent' | 'service'.
Seed principals are the minimum needed for Genesis. API keys below
are DEV-ONLY placeholders and must be rotated before any non-local
use; only SHA-256 hashes are stored.
"""
from __future__ import annotations

import hashlib

from pydantic import BaseModel


class Principal(BaseModel):
    principal_id: str
    principal_type: str  # human | agent | service
    display_name: str
    authority_class: str = "STANDARD"


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


# principal_id -> (Principal, sha256(api_key)). DEV KEYS ONLY.
SEED_PRINCIPALS: dict[str, tuple[Principal, str]] = {
    "human:sean": (
        Principal(principal_id="human:sean", principal_type="human",
                  display_name="Sean", authority_class="HUMAN_SOVEREIGN"),
        _key_hash("sail-dev-human-sean"),
    ),
    "agent:muse": (
        Principal(principal_id="agent:muse", principal_type="agent",
                  display_name="Muse", authority_class="AGENT"),
        _key_hash("sail-dev-agent-muse"),
    ),
    "agent:ralph": (
        Principal(principal_id="agent:ralph", principal_type="agent",
                  display_name="Ralph5Ultra", authority_class="AGENT"),
        _key_hash("sail-dev-agent-ralph"),
    ),
    "service:nexus": (
        Principal(principal_id="service:nexus", principal_type="service",
                  display_name="Sovereign Nexus", authority_class="SERVICE"),
        _key_hash("sail-dev-service-nexus"),
    ),
}


def get_principal(principal_id: str) -> Principal | None:
    entry = SEED_PRINCIPALS.get(principal_id)
    return entry[0] if entry else None


def list_principals() -> list[Principal]:
    return [entry[0] for entry in SEED_PRINCIPALS.values()]
