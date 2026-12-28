"""Provider-independent voice interface, Windows WinMM device inventory, and Hinglish lexicon."""

from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
from typing import Any

from stela.config import StelaConfig
from stela.guardian.secrets import SecretVault


def enumerate_winmm_audio_devices() -> dict[str, list[dict[str, Any]]]:
    """Enumerate live Windows microphone and speaker endpoints via winmm.dll."""
    if os.name != "nt":
        return {"inputs": [], "outputs": []}

    class WAVEINCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_ushort),
            ("wPid", ctypes.c_ushort),
            ("vDriverVersion", ctypes.c_uint),
            ("szPname", ctypes.c_wchar * 32),
            ("dwFormats", ctypes.c_ulong),
            ("wChannels", ctypes.c_ushort),
            ("wReserved1", ctypes.c_ushort),
        ]

    class WAVEOUTCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", ctypes.c_ushort),
            ("wPid", ctypes.c_ushort),
            ("vDriverVersion", ctypes.c_uint),
            ("szPname", ctypes.c_wchar * 32),
            ("dwFormats", ctypes.c_ulong),
            ("wChannels", ctypes.c_ushort),
            ("wSupport", ctypes.c_ulong),
            ("wReserved1", ctypes.c_ushort),
        ]

    winmm = ctypes.windll.winmm
    inputs: list[dict[str, Any]] = []
    outputs: list[dict[str, Any]] = []

    for i in range(winmm.waveInGetNumDevs()):
        caps = WAVEINCAPSW()
        if winmm.waveInGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            inputs.append({"index": i, "name": caps.szPname, "channels": caps.wChannels})

    for i in range(winmm.waveOutGetNumDevs()):
        caps = WAVEOUTCAPSW()
        if winmm.waveOutGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            outputs.append({"index": i, "name": caps.szPname, "channels": caps.wChannels})

    return {"inputs": inputs, "outputs": outputs}


class VoiceRegistry:
    """Tracks voice provider availability, quiet/recording rules, and editable pronunciation dictionary."""

    def __init__(self, config: StelaConfig, vault: SecretVault) -> None:
        self._config = config
        self._vault = vault
        self._lexicon_path: Path = config.data_folder / "pronunciation.json"
        if not self._lexicon_path.exists():
            self._save_lexicon(
                {
                    "STELA": "STEH-lah",
                    "Hinglish": "HING-lish",
                    "FastAPI": "fast A-P-I",
                    "YouTube": "YOU-tube",
                    "vidIQ": "vid-I-Q",
                }
            )

    def _save_lexicon(self, data: dict[str, str]) -> None:
        self._lexicon_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def get_lexicon(self) -> dict[str, str]:
        return json.loads(self._lexicon_path.read_text(encoding="utf-8"))

    def set_term(self, term: str, pronunciation: str) -> dict[str, str]:
        lex = self.get_lexicon()
        lex[term] = pronunciation
        self._save_lexicon(lex)
        return lex

    def status(self) -> dict[str, Any]:
        gemini_ready = self._vault.has_secret("GEMINI_API_KEY") or bool(os.environ.get("GEMINI_API_KEY"))
        return {
            "provider_order": self._config.voice.provider_order,
            "languages": self._config.voice.languages,
            "wake_phrase": self._config.voice.wake_phrase,
            "quiet_mode": self._config.modes.quiet_mode,
            "privacy_mode": self._config.modes.privacy_mode,
            "gemini_live": {
                "configured": gemini_ready,
                "status": "READY_FOR_HANDSHAKE" if gemini_ready else "UNCONFIGURED",
            },
            "local_multilingual_pipeline": {
                "status": "PLANNED_PHASE_3",
                "note": "Requires faster-whisper + kokoro-onnx installation in Phase 3.",
            },
            "audio_devices": enumerate_winmm_audio_devices(),
        }
