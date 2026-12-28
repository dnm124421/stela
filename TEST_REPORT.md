# TEST_REPORT.md — Executable Verification Matrix & Evidence

**Environment:** Windows 11 (`x64`), Python `3.12`, SQLite `3.49`, `.NET Framework 4.x csc.exe`, Inno Setup `6.7.3`

## Automated Test Suite (Phase 1)
Executed via `python -m unittest discover -s tests -v`: **13 passed, 0 failed** (`3.663s`)

| Test File / Case | Covered Requirements | Result | Verified Behavior |
| --- | --- | --- | --- |
| `test_contracts_and_tasks.py` (2 tests) | EventBus debouncing, Task lifecycle & idempotency | **PASS** | Deduplication, `QUEUED->PLANNED->RUNNING->VERIFYING->SUCCEEDED`, invalid transition rejection, idempotent replay |
| `test_memory_continuity.py` (1 test) | Durable memory, entity links, contradictions, corrections, export, delete | **PASS** | Persistence across SQLite close/reopen, entity links, contradiction flagging, superseding correction history, JSON export, deletion |
| `test_guardian_security.py` (4 tests) | Untrusted input boundary, approval invalidation, DPAPI/Vault secrets, redaction, E-Stop | **PASS** | Blocks `untrusted_external` consequential/privilege ops, invalidates approval on param change, DPAPI/Vault round-trip, log redaction, E-Stop gating |
| `test_router_and_budget.py` (2 tests) | Fast/Deep routing, `INR 0` budget guard, Awakening mode isolation | **PASS** | Fast vs Deep routing, `INR 0` enforcement (`blocked_budget`), honest offline fallback, Awakening mode switching (`grants_permissions == False`) |
| `test_discipline_and_predict.py` (2 tests) | Routine windows, recording/research protection, overdue/conflict risks | **PASS** | Enforcement vs personal time, active research, recording override, `Disabled` mode, overdue/sponsor/conflict detection |
| `test_e2e_and_api.py` (2 tests) | Windows UIA helper, Notepad launch+verify, FastAPI auth | **PASS** | Built & pinged `stela-uia.exe`, queried monitors, executed `open notepad` (`SUCCEEDED` + PID verified + cleaned up), verified 401/200 FastAPI IPC endpoints |

## Windows Packaging & Clean Lifecycle Verification (`v0.1.0`)
- **Build:** `python scripts/build_installer.py` -> `STELA-Setup-v0.1.0.exe` (`15,394,682` bytes, SHA-256 `35d69ec1d702def5b740abd7f52d0d8df7b4a8fd85febf8d294512517c258d03`).
- **Silent Install:** Exited `0`; created `stela.exe`, `unins000.exe`, Start Menu `STELA.lnk`, and `Uninstall STELA.lnk`.
- **Standalone Launch:** Tested installed `stela.exe` with `PYTHONPATH` unset and isolated `STELA_DATA_DIR`: `--version`, `status` (`SUCCEEDED`, UIA `monitors.ok == True`), `run "Stela, awaken nova"`, and `remember`/`recall` round-trip all passed.
- **Silent Uninstall:** `unins000.exe` exited `0` and cleanly removed install directory and Start Menu shortcuts.
- **Unverified Scope:** Interactive GUI Inno Setup wizard clicks, Windows SmartScreen UI on a separate non-dev PC, and Phases 2–9 features (transparent desktop overlay, live voice audio, OAuth connectors, cloud/mobile sync) are **not yet implemented or verified**.
