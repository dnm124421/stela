# STELA

**[Download for Windows (Latest Release)](https://github.com/dnm124421/stela/releases/latest)**

> **Windows SmartScreen Notice:** The current release installer (`STELA-Setup-v0.2.0.exe`) and bundled executables (`StelaShell.exe`, `stela.exe`) are **unsigned**. Windows Defender SmartScreen may display an *"Unknown publisher"* warning when launching the installer. Choose **More info -> Run anyway** only after verifying the published `SHA-256` checksum on the release page.

STELA is an autonomous personal intelligence system and transparent desktop HUD for Windows 11 designed for technology creators, developers, and entrepreneurs. It pairs a real-time per-pixel alpha HUD overlay (`StelaShell.exe` on Edge WebView2) with an event-driven intelligence loop (`OBSERVE -> UNDERSTAND -> PREDICT -> PLAN -> AUTHORIZE -> ACT -> VERIFY -> LEARN`), durable local SQLite memory, Windows UI Automation, and strict permission/spending boundaries.

---

## Current Release Scope (`v0.2.0` — Transparent Desktop HUD + Phase 1 Intelligence Core)

### What Is Implemented & Tested
- **Transparent Windows 11 Desktop HUD (`StelaShell.exe` + `stela/ui/`):**
  - True 8-bit per-pixel alpha composition over Windows (`WS_EX_NOREDIRECTIONBITMAP` + `DwmExtendFrameIntoClientArea`) with dynamic `WS_EX_TRANSPARENT` click-through over empty areas and automatic passthrough in Ambient mode.
  - **Live Telemetry Panels:** Real CPU %, Memory %, GPU adapter, Disk space, Network Down/Up rates, 3D-perspective per-core load history (`psutil`), Today routine/risk timeline, Storage tubes, and live Connector statuses.
  - **Central Optical Core & Precision Dial:** 60 FPS animated 12-hour/60-minute clock dial with interactive gaze tilt, **Awakening Eye Modes** (`Nova`, `Tide`, `Ember`, `Frost`, `Verdant`, `Volt`, `Eclipse`, `Celestial`, `Normal`), and toggleable Deep Optical core mode.
  - **Editorial Control Center (`Controls`):** Manage encrypted API keys (`GEMINI_API_KEY`, `GITHUB_TOKEN`), Autonomy/Discipline/Quiet/Reduced-Motion toggles, durable memory inspection/deletion, Audit Log viewer, and Emergency Stop.
  - **Tray Icon & Global Hotkey:** System tray menu + `Ctrl+Alt+Space` global hotkey toggling seamlessly between the full HUD and the compact floating Ambient Eye orb.
- **Dual-Path Intelligence Core (`CORTEX`):** Deterministic Fast Path commands (`status`, `disk`, `foreground`, `daily plan`, `remember`, `correct`, `recall`, `open <app>`, `stela, awaken ...`, `emergency stop`) plus Deep Path fallback with strict `INR 0` budget ledger enforcement.
- **Durable Relational & FTS5 Memory (`MEMORY`):** SQLite WAL database (`data/stela.db`) storing typed entities, links, confirmation status, contradiction detection, superseding corrections, JSON export, and deletion.
- **Security & Least-Privilege Policy (`GUARDIAN`):** Observer / Balanced / Autonomous modes, untrusted external input isolation, parameter-digest approval invalidation, Windows Credential Manager + Windows DPAPI secret storage, secret redaction in audit logs, and Emergency Stop.
- **Windows Control & Isolated UIA (`CONTROL` / `VISION`):** `.NET Framework 4.x` subprocess helper (`stela-uia.exe`) reporting DPI-aware foreground window metadata, DWM extended frame bounds, monitor scales, and `GraphicsCaptureProgrammatic` policy; allowlisted app launch (`notepad`, `calc`, `explorer`, `paint`, `taskmgr`) with PID verification.
- **Dark Native Windows Installer (`STELA-Setup-v0.2.0.exe`):** Self-contained `.NET 4.x` setup window requiring no administrator rights, installing per-user with Start Menu / optional Desktop & Startup shortcuts and a standalone uninstaller (`Uninstall.exe`).

### Upcoming Phases (Not Yet Implemented in `v0.2.0`)
- **Phase 3:** Gemini Live native-audio real-time voice conversation and local multilingual EN/HI/Hinglish ASR+TTS fallback (the HUD currently provides a local microphone level monitor and text command console).
- **Phase 4–9:** Full computer-use visible cursor/annotations, Google/YouTube/vidIQ/GitHub OAuth connectors, independent cloud worker + mobile PWA companion, and signed distribution.

---

## System Requirements

- **OS:** Windows 11 (64-bit) or Windows 10 (build 19041+, 64-bit) with Microsoft Edge WebView2 Runtime (preinstalled on Windows 11)
- **RAM:** 8 GB minimum (16 GB+ recommended when running future local speech/LLM models)
- **Storage:** ~250 MB free for the packaged Windows installation
- **Build from Source (Optional):** Python 3.12+, Git, and Windows built-in `.NET Framework 4.x` (`csc.exe`)

---

## Installation

### Option A: Windows Installer (Recommended)
1. Download `STELA-Setup-v0.2.0.exe` and `STELA-Setup-v0.2.0.exe.sha256` from the [Latest Release](https://github.com/dnm124421/stela/releases/latest).
2. Verify the SHA-256 hash in PowerShell:
   ```powershell
   Get-FileHash .\STELA-Setup-v0.2.0.exe -Algorithm SHA256
   ```
3. Run `STELA-Setup-v0.2.0.exe` (installs per-user under `%LocalAppData%\Programs\STELA`, creates Start Menu / optional Desktop shortcuts, and registers **STELA** in Windows **Installed apps** with `Uninstall.exe`).
4. Launch **STELA** from the Start Menu (`StelaShell.exe`) or press `Ctrl+Alt+Space` anytime to toggle between the HUD and the floating Ambient Eye.

### Option B: Run from Source
```powershell
git clone https://github.com/dnm124421/stela.git
cd stela
pip install -e .
python scripts/build_win_helper.py
python scripts/build_shell.py
.\helpers\bin\StelaShell.exe
```

---

## Configuration & Setup

1. Open **Controls** in the STELA HUD dock (`Ctrl+Alt+Space` -> **Controls**) to configure Autonomy/Discipline modes, Reduced Motion, Quiet Mode, or encrypted API keys (`GEMINI_API_KEY`, `GITHUB_TOKEN`).
2. Or copy `.env.example` to `.env` (never commit `.env`) / create `%LocalAppData%\STELA\data\local_config.yaml` (or `data/local_config.yaml` from source) to override timezone, schedule windows, and spending limits:
   ```yaml
   owner:
     timezone: America/New_York
     work_start: "09:00"
     personal_time_start: "12:00"
     personal_time_end: "12:45"
   budget:
     additional_spending_limit: 0.0
   ```
3. By default, `additional_spending_limit` is `0.0` INR and all external cloud connectors report `UNCONFIGURED`.

---

## `"Stela, awaken"` Commands

Run these from the HUD Command box or CLI (`stela.exe run "..."`). Switching modes changes visual presence and assistant focus only — it **never** grants permissions or raises autonomy.

| Command | Action | Assistant Focus |
| --- | --- | --- |
| `Stela, awaken` | Enter last-used eye mode (first time: `Nova`) | Planning the day |
| `Stela, awaken nova` | 8-ray starburst, gold on indigo | Planning the day |
| `Stela, awaken tide` | Three nested wave crescents, teal | Research and reading |
| `Stela, awaken ember` | Hexagon iris with drifting sparks, amber | Coding and building |
| `Stela, awaken frost` | Six-arm ice lattice, pale cyan | Focus: mute non-urgent alerts |
| `Stela, awaken verdant` | Spiral of leaves, emerald | Breaks and wellbeing reminders |
| `Stela, awaken volt` | Broken concentric arcs, violet-white | Computer control |
| `Stela, awaken eclipse` | Black disc with thin silver corona (30 FPS) | Recording and gaming: minimal |
| `Stela, awaken celestial` | Orbiting rings and nine points | Full overview of commitments |
| `Stela, next eye` | Cycle through available eye modes | Updates active mode |
| `Stela, rest` | Return to restrained Ambient Eye mode | Click-through desktop standby |

---

## Known Issues

See [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for current limitations, including:
- The live voice conversation pipeline (Phase 3) and OAuth cloud connectors (Phase 5) are not yet included in `v0.2.0`; the HUD microphone button provides local waveform monitoring only.
- The Windows installer and executables are unsigned, so Windows SmartScreen may warn before execution.
- Restricted/sandboxed Windows tokens may deny `CredWriteW`; `SecretVault` automatically falls back to OS-backed Windows DPAPI (`CryptProtectData`).

---

## Project Records & Licensing

- Architecture & Docs: [PROJECT_SPEC.md](PROJECT_SPEC.md), [ARCHITECTURE.md](ARCHITECTURE.md), [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), [SECURITY.md](SECURITY.md), [INTEGRATIONS.md](INTEGRATIONS.md), [ROADMAP.md](ROADMAP.md), [STATUS.md](STATUS.md), [TEST_REPORT.md](TEST_REPORT.md)
- Third-Party Notices: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)
