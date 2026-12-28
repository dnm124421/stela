"""Authenticated local FastAPI IPC/companion API bound exclusively to 127.0.0.1."""

from __future__ import annotations

import hmac
import os
import secrets
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel

from stela.contracts import TrustLevel
from stela.cortex.engine import StelaEngine


class CommandRequest(BaseModel):
    command: str
    trust_level: TrustLevel = TrustLevel.OWNER
    approval_id: str | None = None
    idempotency_key: str | None = None


class ApprovalCreateRequest(BaseModel):
    action_name: str
    target: str
    scope: str = "local"
    params: dict[str, Any]
    reason: str = "Owner explicit approval via local API"


def create_app(engine: StelaEngine | None = None, ipc_token: str | None = None) -> tuple[FastAPI, str]:
    owned_engine = engine is None
    stela_engine = engine or StelaEngine()
    token = ipc_token or os.environ.get("STELA_IPC_TOKEN") or secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            if owned_engine:
                stela_engine.close()

    app = FastAPI(title="STELA Local IPC", version="0.1.0", lifespan=lifespan)

    def require_token(authorization: str | None = Header(default=None)) -> None:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
        supplied = authorization[len("Bearer "):].strip()
        if not hmac.compare_digest(supplied, token):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bearer token")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "service": "stela", "version": "0.1.0"}

    @app.post("/v1/command", dependencies=[Depends(require_token)])
    def run_command(req: CommandRequest) -> dict[str, Any]:
        return stela_engine.execute_command(
            req.command,
            trigger="local_api",
            trust_level=req.trust_level,
            approval_id=req.approval_id,
            idempotency_key=req.idempotency_key,
        )

    @app.get("/v1/status", dependencies=[Depends(require_token)])
    def get_status() -> dict[str, Any]:
        return stela_engine.execute_command("status", trigger="local_api_status")

    @app.get("/v1/memory/export", dependencies=[Depends(require_token)])
    def export_memory() -> dict[str, Any]:
        return stela_engine.store.export_memory()

    @app.get("/v1/audit", dependencies=[Depends(require_token)])
    def list_audit(limit: int = 50) -> dict[str, Any]:
        return {"audit": [a.model_dump() for a in stela_engine.audit.recent(limit=limit)]}

    @app.post("/v1/approvals", dependencies=[Depends(require_token)])
    def create_approval(req: ApprovalCreateRequest) -> dict[str, Any]:
        rec = stela_engine.guardian.grant_approval(
            correlation_id="api_owner_approval",
            action_name=req.action_name,
            target=req.target,
            scope=req.scope,
            params=req.params,
            reason=req.reason,
        )
        return rec.model_dump()

    @app.post("/v1/emergency-stop", dependencies=[Depends(require_token)])
    def emergency_stop() -> dict[str, Any]:
        return stela_engine.execute_command("emergency stop", trigger="local_api_estop")

    return app, token
