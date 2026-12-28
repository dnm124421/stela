# TEST_REPORT.md — Executable Verification Matrix & Evidence

**Environment:** Windows 11 (`x64`), Python `3.12`, SQLite `3.49`, `.NET Framework 4.x csc.exe`

## Automated Test Suite (Phase 1)
Executed via `python -m unittest discover -s tests -v`:

| Test File / Case | Covered Requirements | Result | Verified Behavior |
| --- | --- | --- | --- |
| `test_contracts_and_tasks.py` (2 tests) | EventBus debouncing, Task lifecycle & idempotency | **PASS** | Deduplication, `QUEUED->PLANNED->RUNNING->VERIFYING->SUCCEEDED`, invalid transition rejection, idempotent replay |
| `test_memory_continuity.py` (1 test) | Durable memory, entity links, contradictions, corrections, export, delete | **PASS** | Persistence across SQLite close/reopen, entity links, contradiction flagging, superseding correction history, JSON export, deletion |
| `test_guardian_security.py` (4 tests) | Untrusted input boundary, approval invalidation, DPAPI/Vault secrets, redaction, E-Stop | **PASS** | Blocks `untrusted_external` consequential/privilege ops, invalidates approval on param change, DPAPI/Vault round-trip, log redaction, E-Stop gating |
| `test_router_and_budget.py` (2 tests) | Fast/Deep routing, `INR 0` budget guard, Awakening mode isolation | **PASS** | Fast vs Deep routing, `INR 0` enforcement (`blocked_budget`), honest offline fallback, Awakening mode switching (`grants_permissions == False`) |
| `test_discipline_and_predict.py` (2 tests) | Routine windows, recording/research protection, overdue/conflict risks | **PASS** | Enforcement vs personal time, active research, recording override, `Disabled` mode, overdue/sponsor/conflict detection |
| `test_e2e_and_api.py` (2 tests) | Windows UIA helper, Notepad launch+verify, FastAPI auth | **PASS** | Built & pinged `stela-uia.exe`, queried monitors, executed `open notepad` (`SUCCEEDED` + PID verified + cleaned up), verified 401/200 FastAPI IPC endpoints |

## Remaining Acceptance Matrix (Phases 2–9)
- Transparent desktop overlay (`AT-03`), live visual intelligence cards (`AT-04`), multilingual voice & latency (`AT-02`, `AT-05`), computer-use visual cursor (`AT-07`), live connectors (`AT-09`, `AT-14`), Optical Core & sound (`AT-11`, `AT-12`), cloud/mobile (`AT-13`), and soak/recovery (`AT-16`, `AT-17`, `AT-18`) remain **Not Started / Unverified** until Phases 2–9.
