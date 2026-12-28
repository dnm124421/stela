# THIRD_PARTY_LICENSES.md — Dependency and Reference Audit Register

## 1. Inspected Reference Repositories
| Repository | Inspected Commit / Revision | License File Verified | Operating System Assumptions | Reuse Decision |
| --- | --- | --- | --- | --- |
| `https://github.com/saadkamal/opensky` | `97a7d1546070ab07b2663bea89b446e06c5286ef` | **MIT License** | Electron desktop app; `.NET 4.x csc.exe` UIA helper for Windows; macOS/Linux drivers | **Architectural study only.** Adopted design insight of isolating Windows UI Automation in a separate `.NET 4.x csc.exe`-compiled process and checking `GraphicsCaptureProgrammatic` consent registry keys. Implemented cleanly from scratch for STELA. |
| `https://github.com/KenKaiii/Roamies` | `ce779ad68899a3ce0b17afbecf060a8f7885177e` | **GNU AGPL-3.0** | Tauri 2 + Node.js sidecar + Rust helpers | **Architectural study only — zero code copied.** Studied Windows `WS_EX_TOPMOST` / DWM frame bounds pitfalls without importing any AGPL-3.0 code or assets. |

## 2. STELA Runtime & Packaging Dependencies
| Component | License | Purpose |
| --- | --- | --- |
| `fastapi` | MIT | Local authenticated IPC & HTTP API |
| `uvicorn` | BSD-3-Clause | ASGI server |
| `pydantic` | MIT | Typed module boundary contracts |
| `pyyaml` | MIT | Configuration loading |
| `psutil` | BSD-3-Clause | System resource, process, and disk inspection |
| `pillow` | HPND (MIT-like) | Image utilities |
| `numpy` | BSD-3-Clause | Numeric utilities |
| `requests` | Apache-2.0 | Bounded HTTP client |
| `playwright` (optional browser control) | Apache-2.0 | Optional browser automation |
| `PyInstaller` (build/packaging) | GPL-2.0 with Bootloader Exception | Standalone Windows executable bundling |
| `Inno Setup` (installer builder) | Inno Setup License | Windows `STELA-Setup` installer & uninstaller wrapper |

## 3. Audio & Font Provenance
- **Fonts:** Designed for Windows preinstalled system fonts (`Segoe UI`, `Cascadia Mono`, `Consolas`, `Nirmala UI`) — zero unlicensed font redistribution.
- **Audio Assets:** No external copyrighted media bundled.
