# KNOWN_ISSUES.md — Reproducible Bugs, Environment Gaps, and Blockers

1. **KI-001 (Phase 1 CLI/IPC Scope):** `v0.1.0` delivers the intelligence core, durable SQLite memory, Guardian policy engine, `stela-uia.exe` helper, and local FastAPI/CLI shell. The Phase 2 transparent desktop overlay UI and Phase 3 live audio pipeline are **not yet implemented**.
2. **KI-002 (Unsigned Windows Binary):** `STELA-Setup-v0.1.0.exe` and `stela.exe` are unsigned community/pre-release binaries, so Windows Defender SmartScreen may display an "Unknown publisher" prompt on download/install.
3. **KI-003 (Credential Manager Sandbox Fallback):** Restricted or sandboxed Windows process tokens may return `WinError 5 (Access is denied)` on `CredWriteW`; `SecretVault` falls back automatically to OS-backed Windows DPAPI (`CryptProtectData`) encryption in `data/.vault.dpapi.json`.
4. **KI-004 (Unconfigured Cloud Connectors):** External connectors (Gemini, Gmail, Calendar, Drive, Sheets, YouTube, vidIQ, GitHub) default to `UNCONFIGURED` until the user provides valid API keys or completes OAuth onboarding.
5. **KI-005 (Desktop Transparency Pending Phase 2):** True 8-bit per-pixel alpha + selective `WS_EX_TRANSPARENT` over Edge WebView2 / Qt6 on Windows 11 is scheduled and will be visually verified in Phase 2.
