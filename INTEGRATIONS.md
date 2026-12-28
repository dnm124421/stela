# INTEGRATIONS.md — Capability, Access, Quota, and Setup Matrix

**Spending Limit:** `INR 0` default (`budget.additional_spending_limit: 0.0`)

| Connector / Provider | Default Auth Status | Planned / Supported Capabilities | Setup Required | Cost / Quota Guard |
| --- | --- | --- | --- | --- |
| **Windows OS / Local UIA (`stela-uia.exe`)** | Ready (Local) | Foreground window/PID/DWM bounds, monitor DPI, GraphicsCapture policy check | Bundled in installer or built via `scripts/build_win_helper.py` | Zero cost (Local) |
| **Gemini Live / Gemini API** | `UNCONFIGURED` | Bidirectional WebSocket audio/video (`gemini-live-1`, `gemini-live-duplex-1`, `gemini-live-2.5-flash-native-audio` verified on `ai.google.dev`) | Set `GEMINI_API_KEY` via Guardian Vault / env; verify free-tier quota before enabling | Tracks usage ledger; halts on budget limit or 429 |
| **Gmail** | `UNCONFIGURED` | Read/draft scoped threads (Phase 5; sending requires approval) | Google OAuth client + scopes | Free API quota within Google Cloud limits |
| **Google Calendar** | `UNCONFIGURED` | Schedule inspection & timeline proposals (Phase 5) | Google OAuth client + calendar scopes | Free API quota |
| **Google Drive / Sheets** | `UNCONFIGURED` | Asset lookup & validated tracker sync (Phase 5) | Google OAuth client + Drive/Sheets scopes | Free API quota |
| **YouTube / YouTube Studio** | `UNCONFIGURED` | Analytics/metadata read; public changes gated (Phase 5) | YouTube Data API v3 / Analytics OAuth scopes | Daily YouTube API quota units tracked |
| **vidIQ** | `UNCONFIGURED` | Keyword/competitor workflows (Phase 5) | Verify supported API/MCP entitlement & cost | Disabled if paid overage required |
| **GitHub** | `UNCONFIGURED` | Local Git works offline; remote API unauthenticated until token provided | Set `GITHUB_TOKEN` or configure `gh` OAuth | Free REST/GraphQL limits |
| **Local Inference (Whisper / Kokoro / Ollama)** | `UNCONFIGURED` | Offline speech/LLM fallback (Phase 3+) | Install compatible runtime/models sized to available system RAM/VRAM | Zero cost (Local) |
