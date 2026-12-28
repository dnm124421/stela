"""Fast Path vs Deep Path deterministic router with zero-cost budget verification."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from stela.config import StelaConfig
from stela.contracts import ActionRisk, RoutePath, UsageRecord
from stela.memory.store import StelaStore
from stela.nexus.registry import NexusRegistry


@dataclass
class RouteDecision:
    route: RoutePath
    action_name: str
    action_risk: ActionRisk
    objective: str
    params: dict[str, Any] = field(default_factory=dict)
    provider: str = "local_deterministic"
    model: str = "rules-v1"
    estimated_cost_inr: float = 0.0
    degraded_reason: str | None = None


class CortexRouter:
    """Routes simple commands to Fast Path and complex requests to Deep Path within budget."""

    def __init__(self, config: StelaConfig, store: StelaStore, nexus: NexusRegistry) -> None:
        self._config = config
        self._store = store
        self._nexus = nexus

    def classify(self, command_text: str) -> RouteDecision:
        raw = command_text.strip()
        lower = raw.lower()

        if lower in {"emergency stop", "estop", "abort", "halt"}:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="emergency_stop",
                action_risk=ActionRisk.READ_ONLY,
                objective="Activate emergency stop and cancel queued/active work",
            )

        if lower in {"status", "system status", "check status", "health"}:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="system_status",
                action_risk=ActionRisk.READ_ONLY,
                objective="Report live environment, budget, mode, and subsystem status",
            )

        if lower in {"disk", "check disk", "check disk space", "storage"}:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="disk_check",
                action_risk=ActionRisk.READ_ONLY,
                objective="Inspect storage headroom and predict recording space risk",
            )

        if lower in {"foreground", "active window", "what window is open"}:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="foreground_inspect",
                action_risk=ActionRisk.READ_ONLY,
                objective="Inspect active Windows foreground window via isolated UIA helper",
            )

        if lower in {"connectors", "integrations"}:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="connectors_status",
                action_risk=ActionRisk.READ_ONLY,
                objective="Report live authentication and capability status of all connectors",
            )

        if lower in {"audit", "history", "audit log"}:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="audit_list",
                action_risk=ActionRisk.READ_ONLY,
                objective="List recent correlation-traced security audit records",
            )

        if lower in {"what should i do today", "daily plan", "plan today", "briefing"}:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="daily_briefing",
                action_risk=ActionRisk.READ_ONLY,
                objective="Compile realistic daily briefing from schedule, risks, and commitments",
            )

        # Awakening Eye Commands (§30)
        if re.match(r"^(?:stela\s*,?\s*)?rest$", lower):
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="awaken_mode",
                action_risk=ActionRisk.READ_ONLY,
                objective="Return Awakening eye mode to Normal",
                params={"mode": "normal"},
            )
        if re.match(r"^(?:stela\s*,?\s*)?next\s+eye$", lower):
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="awaken_next",
                action_risk=ActionRisk.READ_ONLY,
                objective="Cycle to next Awakening eye mode",
            )
        m_awaken = re.match(r"^(?:stela\s*,?\s*)?awaken(?:\s+([a-z0-9_-]+))?$", lower)
        if m_awaken:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="awaken_mode",
                action_risk=ActionRisk.READ_ONLY,
                objective="Activate Awakening eye visual mode",
                params={"mode": m_awaken.group(1)},
            )

        # Memory commands
        m_rem = re.match(r"^remember(?:\s+decision)?\s*:\s*([^=]+?)\s*=\s*(.+)$", raw, flags=re.IGNORECASE)
        if m_rem:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="memory_save",
                action_risk=ActionRisk.LOW_IMPACT_REVERSIBLE,
                objective=f"Save confirmed decision '{m_rem.group(1).strip()}'",
                params={"subject_key": m_rem.group(1).strip(), "content": m_rem.group(2).strip()},
            )

        m_cor = re.match(r"^correct(?:\s+decision)?\s*:\s*([^=]+?)\s*=\s*(.+)$", raw, flags=re.IGNORECASE)
        if m_cor:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="memory_correct",
                action_risk=ActionRisk.LOW_IMPACT_REVERSIBLE,
                objective=f"Correct confirmed decision '{m_cor.group(1).strip()}'",
                params={"subject_key": m_cor.group(1).strip(), "content": m_cor.group(2).strip()},
            )

        m_rec = re.match(r"^(?:recall|search memory|find memory)\s+(.+)$", raw, flags=re.IGNORECASE)
        if m_rec:
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="memory_search",
                action_risk=ActionRisk.READ_ONLY,
                objective=f"Search durable memory for '{m_rec.group(1).strip()}'",
                params={"query": m_rec.group(1).strip()},
            )

        # App launch & safe folder open
        m_open = re.match(r"^open\s+(.+)$", raw, flags=re.IGNORECASE)
        if m_open:
            target = m_open.group(1).strip()
            if "\\" in target or "/" in target or ":" in target:
                return RouteDecision(
                    route=RoutePath.FAST,
                    action_name="open_folder",
                    action_risk=ActionRisk.LOW_IMPACT_REVERSIBLE,
                    objective=f"Open directory '{target}'",
                    params={"target": target},
                )
            return RouteDecision(
                route=RoutePath.FAST,
                action_name="open_app",
                action_risk=ActionRisk.LOW_IMPACT_REVERSIBLE,
                objective=f"Launch Windows application '{target}'",
                params={"target": target},
            )

        # Deep Path fallback (research / planning / ambiguous natural language)
        connectors = {c.name: c for c in self._nexus.snapshot()}
        gemini_ready = connectors.get("gemini") and connectors["gemini"].status.value == "READY"
        return RouteDecision(
            route=RoutePath.DEEP,
            action_name="deep_reason",
            action_risk=ActionRisk.READ_ONLY,
            objective=f"Deep Path handling for: {raw[:120]}",
            params={"prompt": raw},
            provider="gemini" if gemini_ready else "local_fallback",
            model="gemini-live-1" if gemini_ready else "deterministic-fallback",
            estimated_cost_inr=0.0,
            degraded_reason=None if gemini_ready else "No configured remote AI provider key; running honest offline fallback.",
        )

    def check_and_record_provider_budget(
        self,
        *,
        correlation_id: str,
        provider: str,
        model: str,
        estimated_cost_inr: float,
        input_units: int = 0,
        output_units: int = 0,
    ) -> tuple[bool, str]:
        spent = self._store.total_spend_inr()
        limit = self._config.budget.additional_spending_limit
        if (spent + estimated_cost_inr) > limit:
            self._store.record_usage(
                UsageRecord(
                    correlation_id=correlation_id,
                    provider=provider,
                    model=model,
                    input_units=input_units,
                    output_units=output_units,
                    estimated_cost_inr=estimated_cost_inr,
                    status="blocked_budget",
                )
            )
            return False, f"Budget exhausted/blocked: limit INR {limit:.2f}, spent INR {spent:.2f}, attempted INR {estimated_cost_inr:.2f}."

        self._store.record_usage(
            UsageRecord(
                correlation_id=correlation_id,
                provider=provider,
                model=model,
                input_units=input_units,
                output_units=output_units,
                estimated_cost_inr=estimated_cost_inr,
                status="recorded",
            )
        )
        return True, "within_budget"
