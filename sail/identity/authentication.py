"""Authentication — API-key to principal binding.

A request is authenticated only when the X-Api-Key header matches the
stored SHA-256 hash for a known principal. Unknown keys, missing keys,
and keys presented for a different principal_id are all rejected.
Authentication never grants a capability by itself; it only
identifies who is asking.
"""
from __future__ import annotations

import hashlib

from .principals import SEED_PRINCIPALS, Principal


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def authenticate(api_key: str | None) -> Principal | None:
    if not api_key:
        return None
    digest = _key_hash(api_key)
    for principal, stored_hash in SEED_PRINCIPALS.values():
        if digest == stored_hash:
            return principal
    return None
