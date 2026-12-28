"""Validated local action executor with verification and cancellation support."""

from __future__ import annotations

import os
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psutil

from stela.config import StelaConfig, probe_environment
from stela.control.windows_uia import WindowsUiaBridge

# Safe allowlisted Windows apps that can be launched deterministically in Balanced/Autonomous modes.
SAFE_WINDOWS_APPS: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "paint": ["mspaint.exe"],
    "taskmgr": ["taskmgr.exe"],
}


@dataclass
class ExecutionResult:
    ok: bool
    evidence: dict[str, Any]
    error: str | None = None
    recovery_actions: list[str] | None = None


class ControlExecutor:
    """Executes validated local/Windows actions and verifies real completion."""

    def __init__(self, config: StelaConfig, uia: WindowsUiaBridge) -> None:
        self._config = config
        self._uia = uia
        self._lock = threading.RLock()
        self._spawned_procs: dict[int, subprocess.Popen[bytes]] = {}

    def launch_allowlisted_app(self, app_name: str, cancel_event: threading.Event | None = None) -> ExecutionResult:
        key = app_name.strip().lower()
        cmd = SAFE_WINDOWS_APPS.get(key)
        if not cmd:
            return ExecutionResult(
                ok=False,
                evidence={"requested_app": app_name},
                error=f"App '{app_name}' is not in the safe allowlist ({sorted(SAFE_WINDOWS_APPS)}).",
                recovery_actions=["Request explicit approval or use an allowlisted application name."],
            )
        if cancel_event and cancel_event.is_set():
            return ExecutionResult(ok=False, evidence={"cancelled_before_launch": True}, error="cancelled")

        try:
            proc = subprocess.Popen(cmd)
        except Exception as exc:
            return ExecutionResult(
                ok=False,
                evidence={"cmd": cmd},
                error=f"Launch failed: {exc}",
                recovery_actions=["Verify Windows executable is installed and accessible."],
            )

        with self._lock:
            self._spawned_procs[proc.pid] = proc

        # Verify process actually started (never equate calling Popen with verified completion).
        time.sleep(0.15)
        if cancel_event and cancel_event.is_set():
            self.terminate_pid(proc.pid)
            return ExecutionResult(ok=False, evidence={"pid": proc.pid, "cancelled": True}, error="cancelled")

        running = psutil.pid_exists(proc.pid)
        proc_name = None
        if running:
            try:
                proc_name = psutil.Process(proc.pid).name()
            except psutil.Error:
                pass
        # Note: modern Windows 11 apps like calc/notepad may hand off to an AppFrame/store host and exit wrapper PID.
        # Verify either the spawned PID is alive OR a matching process exists in the active process table.
        expected_exe = cmd[0].lower()
        matching_pids = [
            p.info["pid"]
            for p in psutil.process_iter(["pid", "name"])
            if (p.info.get("name") or "").lower() in {expected_exe, "applicationframehost.exe"}
        ]
        verified = running or bool(matching_pids)
        return ExecutionResult(
            ok=verified,
            evidence={
                "app": key,
                "spawned_pid": proc.pid,
                "spawned_pid_alive": running,
                "process_name": proc_name,
                "matching_pids": matching_pids[:5],
            },
            error=None if verified else f"Launched PID {proc.pid} exited without active target process.",
        )

    def open_safe_folder(self, target_path: str) -> ExecutionResult:
        p = Path(target_path).expanduser().resolve()
        if not p.exists() or not p.is_dir():
            return ExecutionResult(
                ok=False,
                evidence={"target_path": str(p)},
                error=f"Directory does not exist: {p}",
                recovery_actions=["Provide an existing directory path."],
            )
        if os.name == "nt":
            proc = subprocess.Popen(["explorer.exe", str(p)])
            return ExecutionResult(
                ok=True,
                evidence={"opened_dir": str(p), "explorer_pid": proc.pid},
            )
        return ExecutionResult(ok=True, evidence={"verified_dir": str(p)})

    def system_status(self) -> ExecutionResult:
        env = probe_environment(self._config)
        monitors = self._uia.monitors() if self._uia.available else {"ok": False, "error": "uia_unavailable"}
        return ExecutionResult(
            ok=True,
            evidence={"environment": env, "monitors": monitors},
        )

    def inspect_foreground(self) -> ExecutionResult:
        if self._config.modes.privacy_mode:
            return ExecutionResult(
                ok=False,
                evidence={"privacy_mode": True},
                error="Foreground inspection blocked while privacy_mode is active.",
            )
        fg = self._uia.foreground()
        return ExecutionResult(ok=bool(fg.get("ok")), evidence=fg, error=fg.get("error"))

    def terminate_pid(self, pid: int) -> bool:
        with self._lock:
            popen = self._spawned_procs.pop(pid, None)
        terminated = False
        if popen is not None:
            try:
                if popen.poll() is None:
                    popen.terminate()
                    popen.wait(timeout=2.0)
                terminated = True
            except Exception:
                pass
        try:
            proc = psutil.Process(pid)
            proc.terminate()
            proc.wait(timeout=2.0)
            terminated = True
        except psutil.Error:
            pass
        return terminated

    def emergency_abort_spawned(self) -> list[int]:
        terminated: list[int] = []
        with self._lock:
            pids = list(self._spawned_procs.keys())
        for pid in pids:
            if self.terminate_pid(pid):
                terminated.append(pid)
        return terminated
