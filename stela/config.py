"""Validated configuration loader and live Windows environment probe."""

from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import psutil
import yaml
from pydantic import BaseModel, Field

from stela.contracts import (
    AutonomyMode,
    DisciplineMode,
    ExecutionProfile,
    ResourceProfile,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def bundle_root() -> Path:
    """Return read-only asset root (supports PyInstaller _MEIPASS and source checkouts)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass).resolve()
    return REPO_ROOT


def runtime_data_root() -> Path:
    """Return writable data root (respects STELA_DATA_DIR, or %LOCALAPPDATA%\\STELA when frozen)."""
    env_dir = os.environ.get("STELA_DATA_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    if getattr(sys, "frozen", False):
        local_app = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
        return (local_app / "STELA").resolve()
    return REPO_ROOT


class OwnerConfig(BaseModel):
    name: str = "Owner"
    timezone: str = "UTC"
    work_start: str = "09:00"
    personal_time_start: str = "12:00"
    personal_time_end: str = "12:45"
    work_preparation_time: str = "08:50"
    focus_review_time: str = "09:10"
    upload_cadence_days: int = 7


class BudgetConfig(BaseModel):
    currency: str = "INR"
    additional_spending_limit: float = 0.0
    allow_paid_overage: bool = False
    prefer_local_when_offline: bool = True


class ModesConfig(BaseModel):
    autonomy: AutonomyMode = AutonomyMode.BALANCED
    discipline: DisciplineMode = DisciplineMode.CONTEXTUAL
    resource_profile: ResourceProfile = ResourceProfile.BALANCED
    execution_profile: ExecutionProfile = ExecutionProfile.INTERACTIVE
    shutdown_after_overnight: bool = False
    privacy_mode: bool = False
    quiet_mode: bool = False
    reduced_motion: bool = False
    optical_theme: str = "standard"
    awakening_mode: str = "normal"


class PathsConfig(BaseModel):
    data_dir: str = "data"
    db_path: str = "data/stela.db"
    logs_dir: str = "logs"
    helper_exe: str = "helpers/bin/stela-uia.exe"


class VoiceConfig(BaseModel):
    provider_order: list[str] = Field(
        default_factory=lambda: [
            "gemini_live",
            "secondary_realtime",
            "local_multilingual",
            "system_fallback",
        ]
    )
    languages: list[str] = Field(default_factory=lambda: ["en-IN", "hi-IN", "hinglish"])
    wake_phrase: str = "stela"
    interruption_target_ms: int = 150


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8765


class StelaConfig(BaseModel):
    root_dir: Path = Field(default_factory=bundle_root)
    data_root: Path = Field(default_factory=runtime_data_root)
    owner: OwnerConfig = Field(default_factory=OwnerConfig)
    budget: BudgetConfig = Field(default_factory=BudgetConfig)
    modes: ModesConfig = Field(default_factory=ModesConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)

    def resolve_asset_path(self, rel_or_abs: str | Path) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self.root_dir / p).resolve()

    def resolve_data_path(self, rel_or_abs: str | Path) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self.data_root / p).resolve()

    @property
    def db_file(self) -> Path:
        return self.resolve_data_path(self.paths.db_path)

    @property
    def data_folder(self) -> Path:
        return self.resolve_data_path(self.paths.data_dir)

    @property
    def logs_folder(self) -> Path:
        return self.resolve_data_path(self.paths.logs_dir)

    @property
    def helper_exe_path(self) -> Path:
        return self.resolve_asset_path(self.paths.helper_exe)

    def owner_now(self) -> datetime:
        try:
            tz = ZoneInfo(self.owner.timezone)
        except Exception:
            tz = ZoneInfo("UTC")
        return datetime.now(tz)


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = _deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


def load_config(config_path: Path | None = None, root_dir: Path | None = None) -> StelaConfig:
    assets = (root_dir or bundle_root()).resolve()
    writable_root = (root_dir or runtime_data_root()).resolve()
    cfg_path = config_path or (assets / "config" / "default_config.yaml")

    raw: dict[str, Any] = {}
    if cfg_path.exists():
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}

    local_override = writable_root / "data" / "local_config.yaml"
    if local_override.exists():
        over = yaml.safe_load(local_override.read_text(encoding="utf-8")) or {}
        raw = _deep_merge(raw, over)

    owner_raw = raw.setdefault("owner", {})
    if os.environ.get("STELA_TIMEZONE"):
        owner_raw["timezone"] = os.environ["STELA_TIMEZONE"]
    if os.environ.get("STELA_WORK_START"):
        owner_raw["work_start"] = os.environ["STELA_WORK_START"]
    if os.environ.get("STELA_PERSONAL_START"):
        owner_raw["personal_time_start"] = os.environ["STELA_PERSONAL_START"]
    if os.environ.get("STELA_PERSONAL_END"):
        owner_raw["personal_time_end"] = os.environ["STELA_PERSONAL_END"]
    if os.environ.get("STELA_WORK_PREP_TIME"):
        owner_raw["work_preparation_time"] = os.environ["STELA_WORK_PREP_TIME"]
    if os.environ.get("STELA_FOCUS_REVIEW_TIME"):
        owner_raw["focus_review_time"] = os.environ["STELA_FOCUS_REVIEW_TIME"]

    if os.environ.get("STELA_SPENDING_LIMIT_INR"):
        raw.setdefault("budget", {})["additional_spending_limit"] = float(os.environ["STELA_SPENDING_LIMIT_INR"])

    raw["root_dir"] = assets
    raw["data_root"] = writable_root
    cfg = StelaConfig.model_validate(raw)
    cfg.data_folder.mkdir(parents=True, exist_ok=True)
    cfg.logs_folder.mkdir(parents=True, exist_ok=True)
    return cfg


def load_awakening_modes(root_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    path = (root_dir or bundle_root()) / "config" / "awakening_modes.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def probe_environment(cfg: StelaConfig | None = None) -> dict[str, Any]:
    """Measure live hardware, OS, storage, and display without guessing."""
    vm = psutil.virtual_memory()
    probe_dir = cfg.data_folder if cfg else Path.cwd()
    disk_c = shutil.disk_usage(str(probe_dir))
    cpu_pct = psutil.cpu_percent(interval=0.05)

    display_info: dict[str, Any] = {"width": None, "height": None, "monitors": None}
    if os.name == "nt":
        try:
            user32 = ctypes.windll.user32
            try:
                user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
            except Exception:
                try:
                    user32.SetProcessDPIAware()
                except Exception:
                    pass
            display_info = {
                "width": int(user32.GetSystemMetrics(0)),
                "height": int(user32.GetSystemMetrics(1)),
                "monitors": int(user32.GetSystemMetrics(80)),
            }
        except Exception:
            pass

    return {
        "os": platform.platform(),
        "os_version": platform.version(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "cpu_logical_cores": os.cpu_count(),
        "cpu_percent": cpu_pct,
        "ram_total_gb": round(vm.total / 1024**3, 2),
        "ram_available_gb": round(vm.available / 1024**3, 2),
        "ram_percent_used": vm.percent,
        "disk_free_gb": round(disk_c.free / 1024**3, 2),
        "disk_total_gb": round(disk_c.total / 1024**3, 2),
        "display": display_info,
        "local_tz_env": str(datetime.now().astimezone().tzinfo),
        "owner_now": cfg.owner_now().isoformat() if cfg else datetime.now().astimezone().isoformat(),
    }
