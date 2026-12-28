"""Bounded-timeout bridge to helpers/bin/stela-uia.exe."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


class WindowsUiaBridge:
    """Runs stela-uia.exe in an isolated child process so hung apps cannot freeze STELA."""

    def __init__(self, helper_exe: Path, timeout_s: float = 2.5) -> None:
        self._exe = Path(helper_exe)
        self._timeout_s = timeout_s

    @property
    def available(self) -> bool:
        return os.name == "nt" and self._exe.exists()

    def _run(self, cmd: str) -> dict[str, Any]:
        if not self.available:
            return {"ok": False, "error": "helper_unavailable", "path": str(self._exe)}
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                [str(self._exe), cmd, str(os.getpid())],
                capture_output=True,
                text=True,
                timeout=self._timeout_s,
                creationflags=creationflags,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "uia_timeout"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

        out = (proc.stdout or "").strip()
        if not out:
            return {"ok": False, "error": f"empty_output (rc={proc.returncode})"}
        try:
            return json.loads(out)
        except json.JSONDecodeError as exc:
            return {"ok": False, "error": f"invalid_json: {exc}"}

    def ping(self) -> dict[str, Any]:
        return self._run("ping")

    def foreground(self) -> dict[str, Any]:
        return self._run("foreground")

    def controls(self) -> dict[str, Any]:
        return self._run("controls")

    def monitors(self) -> dict[str, Any]:
        return self._run("monitors")

    def capture_policy(self) -> dict[str, Any]:
        return self._run("capture-policy")
