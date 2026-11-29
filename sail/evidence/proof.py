"""Evidence — HMAC proof creation and verification.

A proof binds a canonical request fingerprint to a secret known to
the issuer. Verification recomputes the HMAC; a proof that does not
recompute is INVALID and the decision fails closed. Proofs are
evidence, not authority: a valid proof alone never approves a
request — the decision engine still checks policy, scope, lease and
human approval.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os

DEFAULT_SECRET = "sail-dev-hmac-secret-change-me"


def get_secret() -> str:
    return os.environ.get("SAIL_HMAC_SECRET", DEFAULT_SECRET)


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def create_proof(payload: dict, secret: str | None = None) -> str:
    secret = secret if secret is not None else get_secret()
    return hmac.new(secret.encode("utf-8"), _canonical(payload),
                    hashlib.sha256).hexdigest()


def verify_proof(payload: dict, proof_reference: str | None,
                 secret: str | None = None) -> bool:
    if not proof_reference:
        return False
    secret = secret if secret is not None else get_secret()
    expected = create_proof(payload, secret)
    return hmac.compare_digest(expected, proof_reference)
