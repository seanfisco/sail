"""SQLite store — SAIL's own durable state, WAL mode.

Tables: principals (seeded from identity/principals.py), leases,
decisions, approvals, audit_events. The audit log is append-only and
hash-chained per CONTRACTS.md section 5: event_id UUID, event_type,
actor_id, subject_id, evidence_reference, previous_hash, event_hash
(SHA-256 of canonical JSON excluding event_hash), created_at UTC.
Corrections are new records, never rewrites. SQLite runs in WAL mode
with a transaction per append so concurrent appends cannot corrupt
the chain.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .identity.principals import SEED_PRINCIPALS

GENESIS_PREVIOUS_HASH = "0" * 64


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


class Store:
    def __init__(self, db_path: str | None = None):
        if db_path is None:
            db_path = os.environ.get("SAIL_DB_PATH") or str(
                Path(__file__).resolve().parent.parent / "sail.db")
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS principals (
            principal_id TEXT PRIMARY KEY,
            principal_type TEXT NOT NULL,
            display_name TEXT NOT NULL,
            authority_class TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS leases (
            lease_id TEXT PRIMARY KEY,
            principal_id TEXT NOT NULL,
            capability TEXT NOT NULL,
            resource_scope TEXT NOT NULL,
            issued_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            issuer_id TEXT NOT NULL,
            policy_version TEXT NOT NULL,
            approval_reference TEXT NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS decisions (
            decision_id TEXT PRIMARY KEY,
            principal_id TEXT NOT NULL,
            capability TEXT NOT NULL,
            resource_scope TEXT NOT NULL,
            decision TEXT NOT NULL,
            policy_version TEXT NOT NULL,
            evidence_references TEXT NOT NULL,
            proof_reference TEXT,
            verification_status TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS approvals (
            approval_id TEXT PRIMARY KEY,
            principal_id TEXT NOT NULL,
            capability TEXT NOT NULL,
            resource_scope TEXT NOT NULL,
            reason TEXT NOT NULL,
            policy_reference TEXT NOT NULL,
            evidence_references TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            approver_id TEXT NOT NULL,
            approver_type TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            event_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            subject_id TEXT NOT NULL,
            evidence_reference TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """)
        for principal, _ in SEED_PRINCIPALS.values():
            self.conn.execute(
                "INSERT OR IGNORE INTO principals VALUES (?,?,?,?)",
                (principal.principal_id, principal.principal_type,
                 principal.display_name, principal.authority_class))
        self.conn.commit()

    # -- audit log -----------------------------------------------------
    def append_audit(self, event_type: str, actor_id: str, subject_id: str,
                     evidence_reference: str) -> dict:
        with self.conn:
            row = self.conn.execute(
                "SELECT event_hash FROM audit_events ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            previous_hash = row["event_hash"] if row else GENESIS_PREVIOUS_HASH
            event_id = str(uuid.uuid4())
            created_at = _utcnow_iso()
            payload = {"event_id": event_id, "event_type": event_type,
                       "actor_id": actor_id, "subject_id": subject_id,
                       "evidence_reference": evidence_reference,
                       "previous_hash": previous_hash,
                       "created_at": created_at}
            event_hash = hashlib.sha256(_canonical(payload)).hexdigest()
            self.conn.execute(
                "INSERT INTO audit_events VALUES (?,?,?,?,?,?,?,?)",
                (event_id, event_type, actor_id, subject_id,
                 evidence_reference, previous_hash, event_hash, created_at))
            return {**payload, "event_hash": event_hash}

    def verify_audit_chain(self) -> dict:
        rows = self.conn.execute(
            "SELECT * FROM audit_events ORDER BY rowid").fetchall()
        previous_hash = GENESIS_PREVIOUS_HASH
        verified = 0
        for row in rows:
            payload = {"event_id": row["event_id"],
                       "event_type": row["event_type"],
                       "actor_id": row["actor_id"],
                       "subject_id": row["subject_id"],
                       "evidence_reference": row["evidence_reference"],
                       "previous_hash": row["previous_hash"],
                       "created_at": row["created_at"]}
            if hashlib.sha256(_canonical(payload)).hexdigest() != row["event_hash"]:
                return {"valid": False, "verified_events": verified,
                        "failed_event": row["event_id"], "reason": "HASH_MISMATCH"}
            if row["previous_hash"] != previous_hash:
                return {"valid": False, "verified_events": verified,
                        "failed_event": row["event_id"], "reason": "BROKEN_PREVIOUS_HASH"}
            previous_hash = row["event_hash"]
            verified += 1
        return {"valid": True, "verified_events": verified, "failed_event": None}

    def list_audit_events(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM audit_events ORDER BY rowid").fetchall()
        return [dict(r) for r in rows]

    # -- leases ---------------------------------------------------------
    def save_lease(self, lease: dict) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO leases VALUES (?,?,?,?,?,?,?,?,?,?)",
                (lease["lease_id"], lease["principal_id"], lease["capability"],
                 json.dumps(lease["resource_scope"]), lease["issued_at"],
                 lease["expires_at"], lease["issuer_id"],
                 lease["policy_version"], lease["approval_reference"],
                 1 if lease.get("revoked") else 0))

    def get_lease(self, lease_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM leases WHERE lease_id=?", (lease_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["resource_scope"] = json.loads(d["resource_scope"])
        d["revoked"] = bool(d["revoked"])
        return d

    def list_leases(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM leases ORDER BY rowid").fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["resource_scope"] = json.loads(d["resource_scope"])
            d["revoked"] = bool(d["revoked"])
            out.append(d)
        return out

    def mark_lease_revoked(self, lease_id: str) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE leases SET revoked=1 WHERE lease_id=?", (lease_id,))

    def find_lease(self, principal_id: str, capability: str,
                   resource: str, now_iso: str) -> dict | None:
        """Return the first non-revoked, unexpired lease covering the
        principal/capability/resource, or None."""
        from .capabilities.leases import _resource_in_scope
        for lease in self.list_leases():
            if lease["revoked"]:
                continue
            if lease["principal_id"] != principal_id:
                continue
            if lease["capability"] != capability:
                continue
            if lease["expires_at"] <= now_iso:
                continue
            if _resource_in_scope(resource, lease["resource_scope"]):
                return lease
        return None

    # -- decisions ------------------------------------------------------
    def save_decision(self, decision: dict) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?)",
                (decision["decision_id"], decision["principal_id"],
                 decision["capability"], json.dumps(decision["resource_scope"]),
                 decision["decision"], decision["policy_version"],
                 json.dumps(decision["evidence_references"]),
                 decision.get("proof_reference"),
                 decision["verification_status"], decision["created_at"]))

    def list_decisions(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM decisions ORDER BY rowid").fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["resource_scope"] = json.loads(d["resource_scope"])
            d["evidence_references"] = json.loads(d["evidence_references"])
            out.append(d)
        return out

    # -- approvals ------------------------------------------------------
    def save_approval(self, approval: dict) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO approvals VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (approval["approval_id"], approval["principal_id"],
                 approval["capability"], json.dumps(approval["resource_scope"]),
                 approval["reason"], approval["policy_reference"],
                 json.dumps(approval["evidence_references"]),
                 approval["expires_at"], approval["approver_id"],
                 approval["approver_type"], approval["status"],
                 approval["created_at"]))

    def get_approval(self, approval_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["resource_scope"] = json.loads(d["resource_scope"])
        d["evidence_references"] = json.loads(d["evidence_references"])
        return d

    def list_approvals(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM approvals ORDER BY rowid").fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["resource_scope"] = json.loads(d["resource_scope"])
            d["evidence_references"] = json.loads(d["evidence_references"])
            out.append(d)
        return out
