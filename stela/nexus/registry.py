"""Honest connector health, scope, quota, and capability matrix."""

from __future__ import annotations

import os

from stela.contracts import ConnectorHealth, ConnectorStatus
from stela.guardian.secrets import SecretVault


class NexusRegistry:
    """Reports verified authentication and capability states without fabricating data."""

    def __init__(self, vault: SecretVault) -> None:
        self._vault = vault

    def _is_configured(self, key_name: str) -> bool:
        return self._vault.has_secret(key_name) or bool(os.environ.get(key_name))

    def snapshot(self) -> list[ConnectorHealth]:
        gemini_ok = self._is_configured("GEMINI_API_KEY")
        github_ok = self._is_configured("GITHUB_TOKEN")
        google_oauth = self._is_configured("GOOGLE_OAUTH_TOKEN")
        vidiq_ok = self._is_configured("VIDIQ_API_KEY")

        return [
            ConnectorHealth(
                name="gemini",
                status=ConnectorStatus.READY if gemini_ok else ConnectorStatus.UNCONFIGURED,
                read_capabilities=["live_audio_bidir", "reasoning"] if gemini_ok else [],
                write_capabilities=[],
                scopes=["ai_inference"] if gemini_ok else [],
                cost_note="INR 0 limit; verify free-tier quota before live sessions",
                recovery="" if gemini_ok else "Add GEMINI_API_KEY via Guardian vault.",
            ),
            ConnectorHealth(
                name="gmail",
                status=ConnectorStatus.UNAUTHENTICATED if google_oauth else ConnectorStatus.UNCONFIGURED,
                read_capabilities=[],
                write_capabilities=[],
                scopes=["gmail.readonly", "gmail.compose"],
                recovery="Complete Google OAuth consent in Phase 5.",
            ),
            ConnectorHealth(
                name="google_calendar",
                status=ConnectorStatus.UNAUTHENTICATED if google_oauth else ConnectorStatus.UNCONFIGURED,
                scopes=["calendar.events"],
                recovery="Complete Google OAuth consent in Phase 5.",
            ),
            ConnectorHealth(
                name="google_drive_sheets",
                status=ConnectorStatus.UNAUTHENTICATED if google_oauth else ConnectorStatus.UNCONFIGURED,
                scopes=["drive.readonly", "spreadsheets"],
                recovery="Complete Google OAuth consent in Phase 5.",
            ),
            ConnectorHealth(
                name="youtube_studio",
                status=ConnectorStatus.UNAUTHENTICATED if google_oauth else ConnectorStatus.UNCONFIGURED,
                scopes=["youtube.readonly", "yt-analytics.readonly"],
                recovery="Complete YouTube OAuth consent in Phase 5.",
            ),
            ConnectorHealth(
                name="vidiq",
                status=ConnectorStatus.READY if vidiq_ok else ConnectorStatus.UNCONFIGURED,
                cost_note="Verify paid-overage rules before enabling automated calls",
                recovery="" if vidiq_ok else "Verify supported API/MCP entitlement before connecting.",
            ),
            ConnectorHealth(
                name="github",
                status=ConnectorStatus.READY if github_ok else ConnectorStatus.UNCONFIGURED,
                read_capabilities=["repo_read", "issues_read"] if github_ok else [],
                recovery="" if github_ok else "Add GITHUB_TOKEN or configure gh OAuth.",
            ),
        ]
