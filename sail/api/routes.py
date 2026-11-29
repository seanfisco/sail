"""SAIL API — FastAPI routes.

Endpoints (all require X-Api-Key, which authenticates a principal):
  POST /api/v1/governance/evaluate
  POST /api/v1/governance/approve
  POST /api/v1/governance/revoke
  GET  /api/v1/governance/decisions
  GET  /api/v1/governance/leases
  GET  /api/v1/governance/constitution
  GET  /api/v1/governance/integrity
  GET  /api/v1/governance/health

No endpoint modifies the constitution, grants a capability without
a lease/approval, or approves on behalf of a human. Approve rejects
agent approvers. Revoke marks a lease revoked (irreversible).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from ..capabilities.revocation import revoke_lease
from ..constitution.laws import get_constitution
from ..db import Store
from ..governance.approval_engine import ApprovalEngine
from ..governance.decision_engine import DecisionEngine, EvaluateRequest
from ..governance.authority_registry import get_authority
from ..identity.authentication import authenticate
from ..identity.principals import get_principal
from ..ledger.synapse_adapter import SynapseAdapter

READ_ONLY_NOTE = "SAIL authorizes; it does not execute the authorized action."


class ApproveRequest(BaseModel):
    approval_id: str


class CreateApprovalRequest(BaseModel):
    principal_id: str
    capability: str
    resource_scope: list[str]
    reason: str
    policy_reference: str = "constitution-1.0"
    evidence_references: list[str] = []
    expires_at: datetime


class RevokeRequest(BaseModel):
    lease_id: str


def create_app(db_path: str | None = None) -> FastAPI:
    store = Store(db_path)
    engine = DecisionEngine(store)
    approvals = ApprovalEngine(store)
    synapse = SynapseAdapter()

    app = FastAPI(title="SAIL", version="1.0.0",
                  description="Sovereign Autonomous Infrastructure Layer — "
                              "deterministic constitutional governance. " + READ_ONLY_NOTE)

    def require_principal(x_api_key: str | None = Header(default=None)):
        principal = authenticate(x_api_key)
        if principal is None:
            raise HTTPException(status_code=401, detail="UNAUTHORIZED")
        return principal

    @app.get("/api/v1/governance/health")
    async def health():
        return {"service": "sail", "version": "1.0.0",
                "authority": get_authority()["authority_id"],
                "synapse_adapter": synapse.status}

    @app.get("/api/v1/governance/constitution")
    async def constitution(principal=Depends(require_principal)):
        return get_constitution()

    @app.get("/api/v1/governance/integrity")
    async def integrity(principal=Depends(require_principal)):
        chain = store.verify_audit_chain()
        return {"constitution": get_constitution(),
                "audit_chain": chain,
                "audit_events": len(store.list_audit_events()),
                "decisions": len(store.list_decisions()),
                "leases": len(store.list_leases()),
                "synapse_adapter": synapse.status,
                "status": "HEALTHY" if chain["valid"] else "FAILED"}

    @app.post("/api/v1/governance/evaluate")
    async def evaluate(req: EvaluateRequest,
                       principal=Depends(require_principal)):
        return engine.evaluate(req, principal.model_dump())

    @app.post("/api/v1/governance/approve")
    async def approve(req: ApproveRequest,
                      principal=Depends(require_principal)):
        result = approvals.approve(req.approval_id, principal.model_dump())
        if result["status"] == "DENIED":
            raise HTTPException(status_code=403, detail=result["reason"])
        return result

    @app.post("/api/v1/governance/approvals")
    async def create_approval(req: CreateApprovalRequest,
                              principal=Depends(require_principal)):
        # The requesting principal must be the subject of the approval.
        if principal.principal_id != req.principal_id:
            raise HTTPException(status_code=403, detail="PRINCIPAL_MISMATCH")
        if get_principal(req.principal_id) is None:
            raise HTTPException(status_code=404, detail="UNKNOWN_PRINCIPAL")
        return approvals.create_request(
            req.principal_id, req.capability, req.resource_scope,
            req.reason, req.policy_reference, req.evidence_references,
            req.expires_at)

    @app.post("/api/v1/governance/revoke")
    async def revoke(req: RevokeRequest,
                     principal=Depends(require_principal)):
        result = revoke_lease(store, req.lease_id, principal.principal_id)
        if result["status"] == "DENIED":
            raise HTTPException(status_code=404, detail=result["reason"])
        return result

    @app.get("/api/v1/governance/decisions")
    async def decisions(principal=Depends(require_principal)):
        return {"decisions": store.list_decisions()}

    @app.get("/api/v1/governance/leases")
    async def leases(principal=Depends(require_principal)):
        return {"leases": store.list_leases()}

    @app.get("/api/v1/governance/approvals")
    async def list_approvals(principal=Depends(require_principal)):
        return {"approvals": store.list_approvals()}

    return app


app = create_app()
