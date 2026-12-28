"""Authenticated local FastAPI IPC/companion API + STELA HUD web static serving."""

from __future__ import annotations

import asyncio
import hmac
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import psutil
from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from stela import __version__
from stela.config import bundle_root
from stela.contracts import AutonomyMode, DisciplineMode, ResourceProfile, TrustLevel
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


class SettingsUpdateRequest(BaseModel):
    autonomy: AutonomyMode | None = None
    discipline: DisciplineMode | None = None
    resource_profile: ResourceProfile | None = None
    quiet_mode: bool | None = None
    privacy_mode: bool | None = None
    reduced_motion: bool | None = None
    optical_theme: str | None = None
    timezone: str | None = None


class VaultSetRequest(BaseModel):
    name: str
    value: str


class _TelemetrySampler:
    """Computes live CPU, per-core, RAM, disk, network throughput, and routine snapshot."""

    def __init__(self, engine: StelaEngine) -> None:
        self._engine = engine
        self._last_net = psutil.net_io_counters()
        self._last_ts = time.monotonic()
        self._gpu_name: str | None = None
        psutil.cpu_percent(interval=None, percpu=True)

    def _detect_gpu_name(self) -> str:
        if self._gpu_name is not None:
            return self._gpu_name
        self._gpu_name = "Integrated / System GPU"
        if os.name == "nt":
            try:
                import winreg

                cls = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cls) as k:
                    for i in range(8):
                        try:
                            sub = winreg.EnumKey(k, i)
                        except OSError:
                            break
                        if sub.isdigit():
                            with winreg.OpenKey(k, sub) as sk:
                                try:
                                    desc = winreg.QueryValueEx(sk, "DriverDesc")[0]
                                    if desc:
                                        self._gpu_name = str(desc)
                                        break
                                except OSError:
                                    pass
            except Exception:
                pass
        return self._gpu_name

    def sample(self) -> dict[str, Any]:
        now_m = time.monotonic()
        dt = max(0.1, now_m - self._last_ts)
        net = psutil.net_io_counters()
        down_bps = max(0.0, (net.bytes_recv - self._last_net.bytes_recv) / dt)
        up_bps = max(0.0, (net.bytes_sent - self._last_net.bytes_sent) / dt)
        self._last_net = net
        self._last_ts = now_m

        cores = psutil.cpu_percent(interval=None, percpu=True)
        if cores and all(c == 0.0 for c in cores):
            cores = psutil.cpu_percent(interval=0.08, percpu=True)
        cpu_total = round(sum(cores) / max(1, len(cores)), 1) if cores else psutil.cpu_percent(interval=None)
        vm = psutil.virtual_memory()

        drives: list[dict[str, Any]] = []
        for part in psutil.disk_partitions(all=False):
            if os.name == "nt" and "cdrom" in part.opts.lower():
                continue
            try:
                u = psutil.disk_usage(part.mountpoint)
                drives.append(
                    {
                        "letter": part.mountpoint.rstrip("\\/"),
                        "used_gb": round(u.used / 1024**3, 1),
                        "free_gb": round(u.free / 1024**3, 1),
                        "total_gb": round(u.total / 1024**3, 1),
                        "percent": round(u.percent, 1),
                    }
                )
            except Exception:
                pass

        owner_now = self._engine.config.owner_now()
        window = self._engine.discipline.current_window(owner_now)
        risks = self._engine.predict.analyze(now=owner_now)
        memories = self._engine.store.search_memory("", limit=8, only_confirmed=False)
        connectors = [c.model_dump() for c in self._engine.nexus.snapshot()]
        avie = self._engine.avie.active_state()
        voice = self._engine.voice.status()

        return {
            "version": __version__,
            "owner_time": owner_now.isoformat(),
            "routine_window": window,
            "system": {
                "cpu_percent": cpu_total,
                "cores": [round(float(c), 1) for c in cores],
                "ram_percent": round(vm.percent, 1),
                "ram_used_gb": round((vm.total - vm.available) / 1024**3, 2),
                "ram_total_gb": round(vm.total / 1024**3, 2),
                "gpu_name": self._detect_gpu_name(),
                "down_bps": round(down_bps, 1),
                "up_bps": round(up_bps, 1),
                "drives": drives,
            },
            "settings": {
                "autonomy": self._engine.config.modes.autonomy.value,
                "discipline": self._engine.config.modes.discipline.value,
                "resource_profile": self._engine.config.modes.resource_profile.value,
                "quiet_mode": self._engine.config.modes.quiet_mode,
                "privacy_mode": self._engine.config.modes.privacy_mode,
                "reduced_motion": self._engine.config.modes.reduced_motion,
                "optical_theme": self._engine.config.modes.optical_theme,
                "timezone": self._engine.config.owner.timezone,
                "spending_limit_inr": self._engine.config.budget.additional_spending_limit,
                "spent_inr": self._engine.store.total_spend_inr(),
                "emergency_stop": self._engine.guardian.emergency_stopped,
            },
            "avie": avie,
            "voice": voice,
            "risks": risks,
            "commitments": [m.model_dump() for m in memories],
            "connectors": connectors,
        }


def create_app(engine: StelaEngine | None = None, ipc_token: str | None = None) -> tuple[FastAPI, str]:
    owned_engine = engine is None
    stela_engine = engine or StelaEngine()
    token = ipc_token or os.environ.get("STELA_IPC_TOKEN") or secrets.token_urlsafe(32)
    sampler = _TelemetrySampler(stela_engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            if owned_engine:
                stela_engine.close()

    app = FastAPI(title="STELA Local IPC", version=__version__, lifespan=lifespan)
    ui_dir = bundle_root() / "stela" / "ui"
    if ui_dir.exists():
        app.mount("/ui-assets", StaticFiles(directory=str(ui_dir)), name="ui-assets")

    def require_token(authorization: str | None = Header(default=None)) -> None:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
        supplied = authorization[len("Bearer "):].strip()
        if not hmac.compare_digest(supplied, token):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bearer token")

    @app.get("/")
    def index(token_q: str | None = None) -> HTMLResponse:
        html_path = ui_dir / "index.html"
        if not html_path.exists():
            return HTMLResponse("<h1>STELA UI assets not found</h1>", status_code=404)
        return HTMLResponse(html_path.read_text(encoding="utf-8"))

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "service": "stela", "version": __version__}

    @app.get("/v1/telemetry", dependencies=[Depends(require_token)])
    def telemetry() -> dict[str, Any]:
        return sampler.sample()

    @app.websocket("/v1/ws")
    async def ws_telemetry(ws: WebSocket) -> None:
        sup = ws.query_params.get("token", "")
        if not sup or not hmac.compare_digest(sup, token):
            await ws.close(code=4401)
            return
        await ws.accept()
        try:
            while True:
                await ws.send_json(sampler.sample())
                await asyncio.sleep(1.0)
        except WebSocketDisconnect:
            pass
        except Exception:
            pass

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

    @app.post("/v1/settings", dependencies=[Depends(require_token)])
    def update_settings(req: SettingsUpdateRequest) -> dict[str, Any]:
        if req.autonomy is not None:
            stela_engine.config.modes.autonomy = req.autonomy
        if req.discipline is not None:
            stela_engine.config.modes.discipline = req.discipline
        if req.resource_profile is not None:
            stela_engine.config.modes.resource_profile = req.resource_profile
        if req.quiet_mode is not None:
            stela_engine.config.modes.quiet_mode = req.quiet_mode
        if req.privacy_mode is not None:
            stela_engine.config.modes.privacy_mode = req.privacy_mode
        if req.reduced_motion is not None:
            stela_engine.config.modes.reduced_motion = req.reduced_motion
        if req.optical_theme is not None:
            stela_engine.config.modes.optical_theme = req.optical_theme
        if req.timezone is not None:
            stela_engine.config.owner.timezone = req.timezone
        return {"ok": True, "telemetry": sampler.sample()}

    @app.post("/v1/vault", dependencies=[Depends(require_token)])
    def set_vault_secret(req: VaultSetRequest) -> dict[str, Any]:
        allowed_keys = {"GEMINI_API_KEY", "GITHUB_TOKEN", "GOOGLE_OAUTH_TOKEN", "VIDIQ_API_KEY"}
        key = req.name.strip().upper()
        if key not in allowed_keys:
            raise HTTPException(status_code=400, detail=f"Unsupported key name: {key}")
        stela_engine.vault.set_secret(key, req.value.strip())
        return {"ok": True, "key": key, "backend": stela_engine.vault.last_backend}

    @app.get("/v1/memory/export", dependencies=[Depends(require_token)])
    def export_memory() -> dict[str, Any]:
        return stela_engine.store.export_memory()

    @app.delete("/v1/memory/{record_id}", dependencies=[Depends(require_token)])
    def delete_memory(record_id: str) -> dict[str, Any]:
        return {"ok": stela_engine.store.delete_memory(record_id), "record_id": record_id}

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

    @app.post("/v1/emergency-stop/clear", dependencies=[Depends(require_token)])
    def clear_emergency_stop() -> dict[str, Any]:
        ok = stela_engine.guardian.clear_emergency_stop("api_owner_reset", owner_confirmed=True)
        return {"ok": ok, "emergency_stop": stela_engine.guardian.emergency_stopped}

    return app, token
