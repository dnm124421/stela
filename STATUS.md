# STATUS.md — Live Project State

**Active Phase:** Phase 2 Complete (`v0.2.0` Transparent Desktop HUD & Dark Installer) -> Ready for Phase 3 (Live Voice)

## Module Status Ledger
| Module / Area | Status | Notes |
| --- | --- | --- |
| Phase 0 Audit & Architecture | Functionally Verified | Toolchains and reference repos audited with revisions & licenses recorded |
| `stela/config.py` & `contracts.py` | Functionally Verified | Pydantic contracts, YAML/JSON/env config, frozen PyInstaller paths, DPI-aware Windows probe |
| `stela/events.py` & `memory/store.py` | Functionally Verified | EventBus debouncing, SQLite WAL + FTS5 search, entity links, contradictions, corrections, export/delete |
| `stela/guardian/` | Functionally Verified | Autonomy policy, approval invalidation, untrusted-data boundary, WinCred + Windows DPAPI vault, log redaction, E-Stop |
| `stela/cortex/` | Functionally Verified | Fast/Deep router, `INR 0` budget guard, full task lifecycle state machine |
| `helpers/win/stela_uia.cs` & `stela/control/` | Functionally Verified | Isolated `.NET 4.x csc.exe` UIA/DWM helper (`stela-uia.exe`), allowlisted app launch + PID verification |
| `helpers/win/StelaShell.cs` & `stela/ui/` | Functionally Verified | Per-pixel alpha WebView2 HUD (`WS_EX_NOREDIRECTIONBITMAP` + `DwmExtendFrameIntoClientArea`), selective `WS_EX_TRANSPARENT` click-through, `Ctrl+Alt+Space`, Tray icon, 60 FPS Optical Core, 8 Awakening Eye modes, Control Center |
| `packaging/StelaSetup.cs` | Functionally Verified | Dark native `.NET 4.x` `STELA-Setup-v0.2.0.exe` + `Uninstall.exe` (zero admin rights, Start Menu + Desktop + Installed apps integration) |
| Voice Pipeline (`VOICE` runtime) | Not Started | Scheduled for Phase 3 (Gemini Live + EN/HI/Hinglish fallback + voice auditions) |

## Exact Next Actions
1. Begin Phase 3 (`VOICE`): integrate authorized Gemini Live WebSocket native-audio session + local multilingual fallback (`faster-whisper` + `kokoro-onnx`) and prepare voice auditions.
2. Begin Phase 4 (`CONTROL` + `VISION`): expand interactive software cursor annotations and browser/app workflows.
