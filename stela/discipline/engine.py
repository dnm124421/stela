"""Schedule-aware focus evaluation and recording/personal-time protection."""

from __future__ import annotations

from datetime import datetime, time
from typing import Any

import psutil

from stela.config import StelaConfig
from stela.contracts import DisciplineMode, ResourceProfile

RECORDING_OR_MEETING_PROCS = frozenset(
    {
        "obs64.exe",
        "obs32.exe",
        "streamlabs obs.exe",
        "zoom.exe",
        "teams.exe",
        "ms-teams.exe",
        "nvidia broadcast.exe",
    }
)


def _parse_hhmm(value: str) -> time:
    hh, mm = value.strip().split(":")
    return time(hour=int(hh), minute=int(mm))


class DisciplineEngine:
    """Evaluates daily routine windows and determines safe reversible focus actions."""

    def __init__(self, config: StelaConfig) -> None:
        self._config = config

    def detect_active_recording_or_meeting(self) -> list[str]:
        active: list[str] = []
        for proc in psutil.process_iter(["name"]):
            name = (proc.info.get("name") or "").lower()
            if name in RECORDING_OR_MEETING_PROCS:
                active.append(name)
        return sorted(set(active))

    def current_window(self, now: datetime | None = None) -> str:
        dt = now or self._config.owner_now()
        t = dt.time()
        p_start = _parse_hhmm(self._config.owner.personal_time_start)
        p_end = _parse_hhmm(self._config.owner.personal_time_end)
        prep = _parse_hhmm(self._config.owner.work_preparation_time)
        work_start = _parse_hhmm(self._config.owner.work_start)

        if prep <= t < work_start:
            return "work_preparation"
        if p_start <= t < p_end:
            return "personal_time"
        if t >= work_start:
            return "work_session"
        return "pre_personal"

    def evaluate_focus(
        self,
        *,
        now: datetime | None = None,
        foreground_title: str = "",
        foreground_process: str = "",
        urgent_work_pending: bool = False,
        research_context_active: bool = False,
        recording_active_override: bool | None = None,
    ) -> dict[str, Any]:
        mode = self._config.modes.discipline
        window = self.current_window(now)
        rec_procs = self.detect_active_recording_or_meeting()
        recording_active = (
            recording_active_override
            if recording_active_override is not None
            else (
                bool(rec_procs)
                or self._config.modes.resource_profile == ResourceProfile.RECORDING
                or self._config.modes.quiet_mode
            )
        )

        # Hard protections: Disabled mode, active recording/meeting, personal time, or legitimate research.
        if mode == DisciplineMode.DISABLED:
            return {"action": "none", "reason": "discipline_disabled", "window": window}
        if recording_active:
            return {
                "action": "defer",
                "reason": "recording_or_quiet_protected",
                "detected_apps": rec_procs,
                "window": window,
            }
        if window == "personal_time":
            return {"action": "none", "reason": "personal_time_protected", "window": window}
        if research_context_active:
            return {"action": "none", "reason": "legitimate_research_activity", "window": window}
        if not urgent_work_pending:
            return {"action": "none", "reason": "no_urgent_work_pending", "window": window}

        # Distinguish genuine distraction signals without assuming YouTube alone is procrastination.
        title_l = foreground_title.lower()
        proc_l = foreground_process.lower()
        distraction_signal = any(k in title_l for k in ("shorts", "netflix", "twitch")) or proc_l in {"steam.exe"}

        if not distraction_signal:
            return {"action": "none", "reason": "context_ambiguous_or_productive", "window": window}

        if mode == DisciplineMode.GENTLE:
            return {
                "action": "remind_gentle",
                "message": "Urgent creator work is queued for today's session.",
                "window": window,
            }
        if mode == DisciplineMode.CONTEXTUAL:
            return {
                "action": "propose_next_action",
                "message": "Urgent deliverable pending during work window; pause playback and open active project?",
                "proposed_intervention": "pause_playback",
                "window": window,
            }
        # Authorized Enforcement: only reversible interventions (pause/minimize, never force-close unsaved work).
        return {
            "action": "reversible_intervention",
            "allowed_interventions": ["pause_playback", "minimize_distraction", "display_priorities"],
            "reversible": True,
            "window": window,
        }
