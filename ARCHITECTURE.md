# ARCHITECTURE.md — Module Boundaries, Contracts, and Data Flow

## 1. Logical Modules (`stela/`)
All 12 modules share strict Pydantic contracts (`stela/contracts.py`) and persist state to a unified local SQLite WAL database (`data/stela.db`) while exposing an authenticated local FastAPI IPC server (`127.0.0.1`).

| Module | Package | Responsibility |
| --- | --- | --- |
| **CORTEX** | `stela/cortex/` | Intent classification, Fast/Deep routing, task state machine (`QUEUED -> PLANNED -> WAITING_FOR_APPROVAL -> RUNNING -> VERIFYING -> SUCCEEDED`), budget enforcement |
| **MEMORY** | `stela/memory/` | Projects, videos, sponsors, people, tasks, commitments, decisions, FTS5 search, correction superseding, JSON export |
| **VISION** | `stela/vision/` | Event-triggered foreground context, Windows GraphicsCapture policy inspection, OCR/accessibility context |
| **CONTROL** | `stela/control/` | Validated Windows actions, `stela-uia.exe` subprocess bridge, Playwright/Win32 execution, cancellation & verification |
| **AVIE** | `stela/avie/` | Validated contextual card schemas (no arbitrary HTML/JS eval), UI mode & Awakening state publishing |
| **VOICE** | `stela/voice/` | Provider-agnostic adapter order (`gemini_live -> secondary -> local -> system`), pronunciation dictionary, device inventory |
| **DISCIPLINE** | `stela/discipline/` | Configurable personal/prep/work/focus schedule windows, recording protection, reversible interventions |
| **NEXUS** | `stela/nexus/` | Connector registry with real capability/auth/scope/quota status (Gemini, Gmail, Calendar, Drive, Sheets, YouTube, vidIQ, GitHub) |
| **CLOUD** | `stela/cloud/` | Offline desktop action queue, idempotent sync envelopes, remote heartbeat state |
| **RESEARCH** | `stela/research/` | Structured video concept evaluation & evidence tracking |
| **PREDICT** | `stela/predict/` | Deterministic deadline conflict, disk headroom, and dependency risk analyzer |
| **GUARDIAN** | `stela/guardian/` | Autonomy policy checks, approval scoping/invalidation, OS Credential Manager / DPAPI secrets, log redaction, audit trail |

## 2. Windows Native Subprocess Boundary (`helpers/win/`)
Following process-isolation lessons from MIT-licensed `opensky` (`windows-helper.cs`), Windows UI Automation (`UIAutomationClient`) can hang indefinitely when an unresponsive desktop app stops answering COM calls.
- `helpers/win/stela_uia.cs` compiles via Windows' built-in `.NET Framework 4.x csc.exe` into `helpers/bin/stela-uia.exe`.
- Runs with `SetThreadDpiAwarenessContext(PER_MONITOR_AWARE_V2)` and `DwmGetWindowAttribute(DWMWA_EXTENDED_FRAME_BOUNDS)` in a bounded-timeout subprocess (`2.5s`), ensuring hung third-party apps cannot freeze STELA.

## 3. Data & Security Boundary
- **Untrusted Inputs:** External mail/web/document/chat payloads carry `trust_level = "untrusted_external"`. GUARDIAN rejects any attempt by untrusted content to elevate autonomy, mutate budget, or trigger consequential actions without an independent owner-scoped approval record.
- **IPC Auth:** Local FastAPI endpoints bind exclusively to `127.0.0.1` and require a per-session random bearer token (`STELA_IPC_TOKEN` or ephemeral memory/session secret).
