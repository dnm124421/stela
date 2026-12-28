# TEST_REPORT.md — Executable Verification Matrix & Evidence

**Environment:** Windows 11 (`x64`), Python `3.12`, SQLite `3.49`, `.NET Framework 4.x csc.exe`, Edge WebView2 Runtime

## Automated Test Suite (`v0.2.0`)
Executed via `python -m unittest discover -s tests -v`: **13 passed, 0 failed** (`4.359s`)

| Test File / Case | Covered Requirements | Result | Verified Behavior |
| --- | --- | --- | --- |
| `test_contracts_and_tasks.py` (2 tests) | EventBus debouncing, Task lifecycle & idempotency | **PASS** | Deduplication, `QUEUED->PLANNED->RUNNING->VERIFYING->SUCCEEDED`, invalid transition rejection, idempotent replay |
| `test_memory_continuity.py` (1 test) | Durable memory, entity links, contradictions, corrections, export, delete | **PASS** | Persistence across SQLite close/reopen, entity links, contradiction flagging, superseding correction history, JSON export, deletion |
| `test_guardian_security.py` (4 tests) | Untrusted input boundary, approval invalidation, DPAPI/Vault secrets, redaction, E-Stop | **PASS** | Blocks `untrusted_external` consequential/privilege ops, invalidates approval on param change, DPAPI/Vault round-trip, log redaction, E-Stop gating |
| `test_router_and_budget.py` (2 tests) | Fast/Deep routing, `INR 0` budget guard, Awakening mode isolation | **PASS** | Fast vs Deep routing, `INR 0` enforcement (`blocked_budget`), honest offline fallback, Awakening mode switching (`grants_permissions == False`) |
| `test_discipline_and_predict.py` (2 tests) | Routine windows, recording/research protection, overdue/conflict risks | **PASS** | Enforcement vs personal time, active research, recording override, `Disabled` mode, overdue/sponsor/conflict detection |
| `test_e2e_and_api.py` (2 tests) | Windows UIA helper, Notepad launch+verify, FastAPI auth + `/`, `/v1/telemetry`, `/v1/settings` | **PASS** | Built & pinged `stela-uia.exe`, queried monitors, executed `open notepad` (`SUCCEEDED` + PID verified + cleaned up), verified FastAPI IPC auth + live telemetry/settings endpoints |

## Transparent Desktop HUD & Dark Native Installer Verification (`v0.2.0`)
- **Build (`scripts/build_installer.py`):** Built PyInstaller `--onedir` standalone bundle + `StelaShell.exe` + `Uninstall.exe` + self-contained dark C# installer `STELA-Setup-v0.2.0.exe` (`16,800,768` bytes, SHA-256 `7e742db705de6ffd4304d31a4121826b6e596e6a8fcfe09346740bcb9bce4034`).
- **Silent Install (`STELA-Setup-v0.2.0.exe /S /D=<clean_temp_dir>`):** Exited `0`; created `StelaShell.exe`, `stela.exe`, `Uninstall.exe`, `installed.txt`, Start Menu `STELA.lnk`, Desktop `STELA.lnk`, and `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\STELA` (`STELA 0.2.0`).
- **Standalone HUD & CLI Launch:** With `PYTHONPATH` unset and isolated `STELA_DATA_DIR`, verified `stela.exe status` (`SUCCEEDED`), `stela.exe run "Stela, awaken nova"`, and `StelaShell.exe --snapshot` capturing a live transparent Windows 11 desktop HUD frame (`562,584` bytes) visually inspected for 8-bit alpha composition, live CPU/RAM/GPU/Disk/3D-cores telemetry, central optical dial, and non-clipped connector pills.
- **Silent Uninstall (`Uninstall.exe /S`):** Exited `0`; cleanly deleted install directory, Start Menu shortcut, Desktop shortcut, and Uninstall registry key.
- **Unverified Scope:** Interactive GUI clicks on the dark `STELA-Setup-v0.2.0.exe` wizard, interactive manual click-through mouse tests on desktop apps under live `StelaShell.exe`, multi-monitor/DPI transitions, execution on a separate Windows 11 PC without Python installed, and Phases 3–9 features (live voice conversation, OAuth connectors, cloud/mobile continuity) remain **Not Verified / Not Yet Implemented**.
