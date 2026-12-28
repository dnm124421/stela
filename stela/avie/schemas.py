"""Validated AVIE component schemas and data-driven Awakening mode controller."""

from __future__ import annotations

from typing import Any

from stela.config import StelaConfig, load_awakening_modes
from stela.contracts import VisualCard


class AvieManager:
    """Maintains current interface/awakening mode and emits validated visual cards."""

    def __init__(self, config: StelaConfig) -> None:
        self._config = config
        self._modes = load_awakening_modes(config.root_dir)
        self._current_awakening = config.modes.awakening_mode if config.modes.awakening_mode in self._modes else "normal"
        self._last_awakened = "nova"
        self._current_ui_mode = "Ambient"
        self._active_cards: list[VisualCard] = []

    @property
    def current_awakening_mode(self) -> str:
        return self._current_awakening

    @property
    def current_ui_mode(self) -> str:
        return self._current_ui_mode

    def list_awakening_modes(self) -> list[str]:
        return list(self._modes.keys())

    def set_awakening_mode(self, mode_name: str | None = None) -> dict[str, Any]:
        """Switch Awakening eye mode (§30). Never alters permissions, autonomy, or approvals."""
        if mode_name is None or not mode_name.strip():
            target = self._last_awakened
        else:
            target = mode_name.strip().lower()

        if target not in self._modes:
            return {
                "ok": False,
                "error": f"Unknown eye mode '{mode_name}'. Available: {', '.join(self._modes.keys())}.",
                "current_mode": self._current_awakening,
            }

        spec = self._modes[target]
        if target != "normal":
            self._last_awakened = target
        self._current_awakening = target
        self._config.modes.awakening_mode = target
        return {
            "ok": True,
            "mode": target,
            "spec": spec,
            "grants_permissions": False,
            "spoken_line": (
                "Returning to restrained mode."
                if target == "normal"
                else f"{spec['name']} eye active. Focus: {spec['assistant_focus']}."
            ),
        }

    def next_awakening_mode(self) -> dict[str, Any]:
        cycle = [m for m in self._modes.keys() if m != "normal"]
        if not cycle:
            return self.set_awakening_mode("normal")
        if self._current_awakening not in cycle:
            return self.set_awakening_mode(cycle[0])
        idx = (cycle.index(self._current_awakening) + 1) % len(cycle)
        return self.set_awakening_mode(cycle[idx])

    def rest(self) -> dict[str, Any]:
        return self.set_awakening_mode("normal")

    def build_card(
        self,
        *,
        schema_type: str,
        title: str,
        items: list[dict[str, Any]],
        subtitle: str | None = None,
        source_attribution: str | None = None,
        mode: str = "Knowledge",
        motion_level: int = 1,
    ) -> VisualCard:
        card = VisualCard(
            schema_type=schema_type,  # type: ignore[arg-type]
            title=title,
            subtitle=subtitle,
            items=items,
            source_attribution=source_attribution,
            mode=mode,
            motion_level=motion_level,  # type: ignore[arg-type]
        )
        self._current_ui_mode = mode
        self._active_cards = [card, *self._active_cards[:4]]
        return card

    def active_state(self) -> dict[str, Any]:
        return {
            "ui_mode": self._current_ui_mode,
            "awakening_mode": self._current_awakening,
            "awakening_spec": self._modes.get(self._current_awakening, {}),
            "reduced_motion": self._config.modes.reduced_motion,
            "quiet_mode": self._config.modes.quiet_mode,
            "active_cards": [c.model_dump() for c in self._active_cards],
        }
