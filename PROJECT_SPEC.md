# PROJECT_SPEC.md — Consolidated Architecture & Configuration Scope

## 1. Mission & Operating Loop
STELA is an autonomous personal intelligence system for Windows 11 creators, developers, and entrepreneurs. Every significant capability executes through:

`OBSERVE -> UNDERSTAND -> PREDICT -> PLAN -> AUTHORIZE -> ACT -> VERIFY -> LEARN`

## 2. Target Platform & Environment Detection
STELA targets **Windows 11 (x64)** desktop systems and dynamically probes OS version, CPU cores, available RAM, storage free space, monitor DPI scales, and WinMM audio endpoints at startup rather than assuming fixed hardware.

## 3. Public Baseline Configuration (`config/default_config.yaml`)
Personal schedule windows, timezone, and spending limits live in user-local overrides (`data/local_config.yaml` or `.env`, both gitignored):
- `owner.timezone`: defaults to `UTC` (overridable via `STELA_TIMEZONE`)
- `owner.work_start` / `personal_time_start` / `personal_time_end` / `work_preparation_time` / `focus_review_time`: configurable routine windows
- `owner.upload_cadence_days`: configurable upload cadence (`7` default)
- `budget.additional_spending_limit`: `INR 0` default (strictly enforced)
- `modes.autonomy`: `Balanced` (`Observer | Balanced | Autonomous`)
- `modes.discipline`: `Contextual` (`Disabled | Gentle | Contextual | Authorized Enforcement`)
- `modes.resource_profile`: `Balanced` (`Eco | Balanced | Performance | Gaming | Recording | Heavy AI`)
- `modes.awakening_mode`: `normal` (`normal | nova | tide | ember | frost | verdant | volt | eclipse | celestial`)

## 4. Roadmap Pillars
1. **Event-Driven Dual-Path Intelligence:** Deterministic Fast Path + bounded Deep Path sharing memory, task lifecycle, and permissions.
2. **Durable Memory & Continuity:** SQLite WAL + FTS5 + entity graph with `confirmed` vs. `extracted_suggestion` vs. `estimate` provenance and superseding corrections.
3. **Creator Operations:** Production lifecycle (`IDEA -> ... -> ANALYSIS`), sponsor/deliverable tracking, daily briefings, and deterministic risk alerts.
4. **Windows Computer Use & Vision:** Isolated UIA/DWM subprocess (`stela-uia.exe`), browser automation, Win32 APIs, and Emergency Stop.
5. **Desktop Overlay & Awakening Themes:** True per-pixel alpha overlay, click-through regions, contextual cards, optical core, and 8 Awakening modes (scheduled Phase 2).
6. **Voice Pipeline:** Provider-agnostic real-time audio + multilingual EN/HI/Hinglish local fallback (scheduled Phase 3).
7. **Cloud & Mobile Continuity:** Separate remote monitoring/queues and scoped companion access (scheduled Phase 7).
8. **Zero-Cost & Security Boundaries:** OS-backed credential storage, untrusted-data isolation, least-privilege approvals, and correlation-traced audit logs.
