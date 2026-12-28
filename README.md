# STELA

**[Download for Windows (Latest Release)](https://github.com/dnm124421/stela/releases/latest)**

> **Windows SmartScreen Notice:** The current release installer (`STELA-Setup-v0.1.0.exe`) and bundled executables are **unsigned**. Windows Defender SmartScreen may display an *"Unknown publisher"* warning when launching the installer. Choose **More info -> Run anyway** only after verifying the published `SHA-256` checksum on the release page.

STELA is an autonomous personal intelligence system for Windows 11 designed for technology creators, developers, and entrepreneurs. It pairs an event-driven intelligence loop (`OBSERVE -> UNDERSTAND -> PREDICT -> PLAN -> AUTHORIZE -> ACT -> VERIFY -> LEARN`) with durable local SQLite memory, Windows UI Automation, strict permission boundaries, and zero-unexpected-cost safeguards.

---

## Current Release Scope (`v0.1.0` — Phase 1 Intelligence Foundation)

### What Is Implemented & Tested Today
- **Dual-Path Routing (`CORTEX`):** Deterministic Fast Path commands (`status`, `disk`, `foreground`, `daily plan`, `remember`, `correct`, `recall`, `open <app>`, `stela, awaken ...`, `emergency stop`) plus Deep Path fallback with strict `INR 0` budget ledger enforcement.
- **Durable Relational & FTS5 Memory (`MEMORY`):** SQLite WAL database (`data/stela.db`) storing typed entities, links, confirmation status (`confirmed` vs. `extracted_suggestion` vs. `estimate`), contradiction detection, superseding correction history, JSON export, and deletion.
- **Security & Least-Privilege Policy (`GUARDIAN`):** Observer / Balanced / Autonomous modes, untrusted external input isolation, parameter-digest approval invalidation, Windows Credential Manager + Windows DPAPI secret storage, secret redaction in audit logs, and Emergency Stop.
- **Windows Control & Isolated UIA (`CONTROL` / `VISION`):** `.NET Framework 4.x` subprocess helper (`stela-uia.exe`) reporting DPI-aware foreground window metadata, DWM extended frame bounds, monitor scales, and `GraphicsCaptureProgrammatic` policy without freezing STELA if an app hangs; allowlisted app launch (`notepad`, `calc`, `explorer`, `paint`, `taskmgr`) with PID verification.
- **Routine & Risk Analysis (`DISCIPLINE` / `PREDICT`):** Configurable personal/work/focus schedule windows, active recording/meeting protection, and deterministic overdue/schedule-conflict/disk-headroom risk detection.
- **Local Authenticated IPC (`API` / `CLI`):** Interactive shell (`stela`), CLI runner (`stela run "..."`), and `127.0.0.1` Bearer-authenticated FastAPI IPC server (`stela serve`).
- **Awakening Eye State Engine (`AVIE` Config):** Data-driven mode registry (`config/awakening_modes.json`) validating permission-neutral switching across `nova`, `tide`, `ember`, `frost`, `verdant`, `volt`, `eclipse`, `celestial`, and `normal`.

### Upcoming Phases (Not Yet Implemented in `v0.1.0`)
- **Phase 2:** Genuine per-pixel alpha transparent desktop overlay, visual cursor/annotations, SVG/shader Optical Core, Awakening GPU backgrounds, and synthesized UI audio.
- **Phase 3:** Gemini Live native-audio real-time voice and local multilingual EN/HI/Hinglish fallback.
- **Phase 4–9:** Full computer-use workflows, Google/YouTube/vidIQ/GitHub connectors, independent cloud worker + mobile PWA companion, and signed distribution.

---

## System Requirements

- **OS:** Windows 11 (64-bit)
- **RAM:** 8 GB minimum (16 GB+ recommended when running future local speech/LLM models)
- **Storage:** ~250 MB free for the packaged Windows installation (plus workspace/media storage)
- **Build from Source (Optional):** Python 3.12+, Git, and Windows built-in `.NET Framework 4.x` (`csc.exe`, preinstalled on Windows 11)

---

## Installation

### Option A: Windows Installer (Recommended)
1. Download `STELA-Setup-v0.1.0.exe` and `STELA-Setup-v0.1.0.exe.sha256` from the [Latest Release](https://github.com/dnm124421/stela/releases/latest).
2. Verify the SHA-256 hash in PowerShell:
   ```powershell
   Get-FileHash .\STELA-Setup-v0.1.0.exe -Algorithm SHA256
   ```
3. Run `STELA-Setup-v0.1.0.exe` (installs per-user under `%LocalAppData%\Programs\STELA`, creates a **STELA** Start Menu shortcut, and registers an uninstaller in Windows **Installed apps**).
4. Launch **STELA** from the Start Menu, or run from PowerShell:
   ```powershell
   & "$env:LOCALAPPDATA\Programs\STELA\stela.exe" status
   ```

### Option B: Run from Source
```powershell
git clone https://github.com/dnm124421/stela.git
cd stela
pip install -e .
python scripts/build_win_helper.py
python -m stela.main status
```

---

## Configuration & Setup

1. Copy `.env.example` to `.env` (never commit `.env`), or create `%LocalAppData%\STELA\data\local_config.yaml` (or `data/local_config.yaml` when running from source) to override timezone, routine schedule windows, and spending limits:
   ```yaml
   owner:
     timezone: America/New_York
     work_start: "09:00"
     personal_time_start: "12:00"
     personal_time_end: "12:45"
   budget:
     additional_spending_limit: 0.0
   ```
2. By default, `additional_spending_limit` is `0.0` INR and all external cloud connectors report `UNCONFIGURED`.

---

## `"Stela, awaken"` Commands (Phase 1 State Engine)

In `v0.1.0`, Awakening commands switch STELA's active eye theme and assistant focus state via the CLI/IPC engine (visual full-screen GPU backgrounds are scheduled for Phase 2). Switching modes **never** grants permissions or changes autonomy.

| Command | Action | Assistant Focus |
| --- | --- | --- |
| `Stela, awaken` | Enter last-used eye mode (first time: `Nova`) | Planning the day |
| `Stela, awaken nova` | 8-ray starburst, gold on indigo | Planning the day |
| `Stela, awaken tide` | Three nested wave crescents, teal | Research and reading |
| `Stela, awaken ember` | Hexagon iris with drifting sparks, amber | Coding and building |
| `Stela, awaken frost` | Six-arm ice lattice, pale cyan | Focus: mute non-urgent alerts |
| `Stela, awaken verdant` | Spiral of leaves, emerald | Breaks and wellbeing reminders |
| `Stela, awaken volt` | Broken concentric arcs, violet-white | Computer control, with visible cursor |
| `Stela, awaken eclipse` | Black disc with thin silver corona | Recording and gaming: silent, minimal |
| `Stela, awaken celestial` | Orbiting rings and nine points | Full overview of commitments |
| `Stela, next eye` | Cycle through available eye modes | Updates active mode |
| `Stela, rest` | Return to restrained `Normal` mode | Default unobtrusive state |

---

## Known Issues

See [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for current limitations, including:
- `v0.1.0` provides the CLI, local IPC API, and Windows UIA helper only; the transparent desktop overlay UI (Phase 2) and live voice pipeline (Phase 3) are not yet included.
- The Windows installer and executable are unsigned, so Windows SmartScreen may warn before execution.
- Restricted/sandboxed Windows tokens may deny `CredWriteW`; `SecretVault` automatically falls back to OS-backed Windows DPAPI (`CryptProtectData`).

---

## Project Records & Licensing

- Architecture & Docs: [PROJECT_SPEC.md](PROJECT_SPEC.md), [ARCHITECTURE.md](ARCHITECTURE.md), [SECURITY.md](SECURITY.md), [INTEGRATIONS.md](INTEGRATIONS.md), [ROADMAP.md](ROADMAP.md), [STATUS.md](STATUS.md), [TEST_REPORT.md](TEST_REPORT.md)
- Third-Party Notices: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)
