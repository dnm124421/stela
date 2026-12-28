"""Privacy-gated screen/accessibility context without continuous background capture."""

from __future__ import annotations

from typing import Any

from stela.config import StelaConfig
from stela.control.windows_uia import WindowsUiaBridge


class VisionContext:
    """Provides event-triggered foreground app context while enforcing privacy exclusions."""

    def __init__(self, config: StelaConfig, uia: WindowsUiaBridge, excluded_apps: set[str] | None = None) -> None:
        self._config = config
        self._uia = uia
        self._excluded_apps = {a.lower() for a in (excluded_apps or {"keepass", "1password", "bitwarden"})}

    def snapshot_context(self) -> dict[str, Any]:
        if self._config.modes.privacy_mode:
            return {"permitted": False, "reason": "privacy_mode_active"}
        fg = self._uia.foreground()
        proc = (fg.get("process_name") or "").lower()
        if proc in self._excluded_apps:
            return {"permitted": False, "reason": f"app_excluded:{proc}"}
        policy = self._uia.capture_policy()
        return {
            "permitted": True,
            "foreground": fg,
            "graphics_capture_blocked": bool(policy.get("blocked", False)),
            "capture_policy": policy,
        }
