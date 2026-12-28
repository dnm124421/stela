# DESIGN_SYSTEM.md — Visual Identity, Transparency, Optical Core, and Sound

**Status:** Baseline Architecture Specified (Desktop overlay UI scheduled for Phase 2)

## 1. Visual Principles
- **Contextual Layer:** Spacious, calm, restrained HUD layered above Windows 11 with true 8-bit per-pixel alpha transparency, non-activating behavior (`WS_EX_NOACTIVATE`), and dynamic click-through (`WS_EX_TRANSPARENT`) outside interactive controls.
- **No Slop:** No permanent dashboard, no fake terminal output, no decorative numbers, no neon-glow clutter, and no always-spinning rings in resting states.

## 2. Starting Palette & Typography
- **Tokens:** Ice White (`#F8FAFC`), Graphite (`#12161E` translucent), Restrained Cyan (`#7DD3FC`), Amber Warning (`#F59E0B`), Verified Green (`#22C55E`), Controlled Optical Red (`#EF4444`).
- **Contrast:** Minimum 4.5:1 text contrast on both dark and light underlying Windows applications via adaptive surface scrims.
- **Typography:** Windows native `Segoe UI` (UI), `Cascadia Mono` / `Consolas` (code/tabular numerals), with `Nirmala UI` fallback for Devanagari / Hinglish.

## 3. Modes & Awakening Eye Themes (`config/awakening_modes.json`)
- **Interface Modes:** `Ambient`, `Conversation`, `Knowledge`, `Execution`, `Mission`, `Focus`, `Research`, `Control Center`.
- **Optical Core:** Procedural vector/shader geometry supporting standard/advanced transitions plus an original geometric public alternative.
- **Awakening Modes:** Data-driven in `config/awakening_modes.json`: `Nova`, `Tide`, `Ember`, `Frost`, `Verdant`, `Volt`, `Eclipse`, `Celestial` (plus `Normal`). Changing modes changes visual/audio presence and assistant focus only — never permissions or autonomy.

## 4. Sound & Motion Policy
- Target 60 FPS active on standard displays (adapting cleanly to high-refresh monitors without continuous max-rate redraws); drop to 30 FPS or static in `Gaming`, `Recording`, `Eco`, or `Heavy AI` profiles.
- Respect `reduced_motion` and `quiet_mode` flags globally.
- Audio cues use original synthesis or cleared licensed assets recorded in `THIRD_PARTY_LICENSES.md`.
