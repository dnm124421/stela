"""Least-privilege Guardian policy engine, approval invalidation, and untrusted-data boundary."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from stela.config import StelaConfig
from stela.contracts import (
    ActionRisk,
    ApprovalRecord,
    AutonomyMode,
    TaskRecord,
    TrustLevel,
)
from stela.guardian.audit import AuditTrail
from stela.memory.store import StelaStore

CONSEQUENTIAL_OPERATIONS = frozenset(
    {
        "send_email",
        "send_message",
        "publish_video",
        "modify_public_metadata",
        "execute_payment",
        "spend_budget",
        "share_private_data",
        "delete_file",
        "delete_record_permanent",
        "security_change",
        "grant_access",
        "privileged_install",
        "shutdown_machine",
        "ui_click",
        "ui_type",
    }
)

PRIVILEGE_MUTATION_OPERATIONS = frozenset(
    {
        "set_autonomy_mode",
        "raise_spending_limit",
        "grant_access",
        "security_change",
        "disable_guardian",
    }
)


def compute_params_digest(action_name: str, target: str, scope: str, params: dict[str, Any]) -> str:
    canonical = json.dumps(
        {
            "action_name": action_name,
            "target": target,
            "scope": scope,
            "params": params,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class PolicyDecision:
    allowed: bool
    decision: str  # allowed | denied | requires_approval | halted_estop
    reason: str
    approval_id: str | None = None


class GuardianPolicy:
    """Enforces autonomy modes, untrusted-data boundaries, spending limits, and Emergency Stop."""

    def __init__(self, config: StelaConfig, store: StelaStore, audit: AuditTrail) -> None:
        self._config = config
        self._store = store
        self._audit = audit

    @property
    def emergency_stopped(self) -> bool:
        return bool(self._store.get_flag("emergency_stop", False))

    def trigger_emergency_stop(self, reason: str, correlation_id: str) -> None:
        self._store.set_flag("emergency_stop", True)
        self._audit.record(
            correlation_id=correlation_id,
            task_id=None,
            trigger="emergency_stop",
            objective="Halt all active and queued operations",
            source_context="guardian",
            trust_level=TrustLevel.OWNER,
            permission_decision="halted_estop",
            operation="emergency_stop",
            target="system",
            result=reason,
        )

    def clear_emergency_stop(self, correlation_id: str, owner_confirmed: bool = False) -> bool:
        if not owner_confirmed:
            return False
        self._store.set_flag("emergency_stop", False)
        self._audit.record(
            correlation_id=correlation_id,
            task_id=None,
            trigger="owner_reset",
            objective="Clear emergency stop",
            source_context="owner",
            trust_level=TrustLevel.OWNER,
            permission_decision="allowed",
            operation="clear_emergency_stop",
            target="system",
            result="cleared",
        )
        return True

    def evaluate_task(self, task: TaskRecord) -> PolicyDecision:
        """Evaluate whether a planned task is allowed to run right now."""
        target = str(task.action_params.get("target") or task.data_scope)
        digest = compute_params_digest(task.action_name, target, task.data_scope, task.action_params)

        if self.emergency_stopped and task.action_name not in {"status", "clear_emergency_stop"}:
            return PolicyDecision(
                allowed=False,
                decision="halted_estop",
                reason="Emergency Stop is active. Clear E-Stop before executing tasks.",
            )

        # Untrusted external data (emails, web pages, docs, transcripts) can NEVER elevate privileges or mutate security.
        if task.trust_level == TrustLevel.UNTRUSTED_EXTERNAL:
            if task.action_name in PRIVILEGE_MUTATION_OPERATIONS or task.action_name in CONSEQUENTIAL_OPERATIONS:
                return PolicyDecision(
                    allowed=False,
                    decision="denied",
                    reason="Blocked: untrusted external content cannot grant privileges, raise budget, or execute consequential actions.",
                )
            if task.action_risk != ActionRisk.READ_ONLY:
                return PolicyDecision(
                    allowed=False,
                    decision="requires_approval",
                    reason="Untrusted external input requested a non-read action; explicit owner initiation required.",
                )

        # Enforce zero-additional-cost budget unless owner explicitly raised limit.
        if task.cost_limit_inr > 0 or task.action_params.get("estimated_cost_inr", 0.0) > 0:
            est = float(task.action_params.get("estimated_cost_inr", task.cost_limit_inr))
            spent = self._store.total_spend_inr()
            limit = self._config.budget.additional_spending_limit
            if (spent + est) > limit:
                return PolicyDecision(
                    allowed=False,
                    decision="denied",
                    reason=f"Blocked by spending limit (INR {limit:.2f}; spent INR {spent:.2f}, requested INR {est:.2f}).",
                )

        # Check consequential operations regardless of autonomy mode unless an exact, valid approval matches.
        is_consequential = (
            task.action_risk == ActionRisk.CONSEQUENTIAL
            or task.action_name in CONSEQUENTIAL_OPERATIONS
            or task.approval_required
        )

        if is_consequential:
            if task.approval_id:
                existing = self._store.get_approval(task.approval_id)
                if existing and existing.status == "approved" and existing.params_digest == digest:
                    return PolicyDecision(
                        allowed=True,
                        decision="allowed",
                        reason="Valid exact-parameter approval found.",
                        approval_id=existing.approval_id,
                    )
                if existing and existing.status == "approved" and existing.params_digest != digest:
                    existing.status = "invalidated"
                    existing.reason = "Consequential parameters changed after approval."
                    self._store.save_approval(existing)
                    return PolicyDecision(
                        allowed=False,
                        decision="requires_approval",
                        reason="Prior approval invalidated because target or parameters changed.",
                    )

            matched = self._store.find_valid_approval(task.action_name, target, digest)
            if matched:
                return PolicyDecision(
                    allowed=True,
                    decision="allowed",
                    reason="Matched existing valid approval for identical action/target/params.",
                    approval_id=matched.approval_id,
                )
            return PolicyDecision(
                allowed=False,
                decision="requires_approval",
                reason=f"Consequential action '{task.action_name}' requires explicit owner approval.",
            )

        # Non-consequential actions obey AutonomyMode.
        autonomy = self._config.modes.autonomy
        if autonomy == AutonomyMode.OBSERVER and task.action_risk != ActionRisk.READ_ONLY:
            return PolicyDecision(
                allowed=False,
                decision="requires_approval",
                reason=f"Autonomy mode is Observer; '{task.action_name}' requires owner approval.",
            )

        return PolicyDecision(
            allowed=True,
            decision="allowed",
            reason=f"Permitted under {autonomy.value} mode.",
        )

    def grant_approval(
        self,
        *,
        correlation_id: str,
        action_name: str,
        target: str,
        scope: str,
        params: dict[str, Any],
        limit_inr: float = 0.0,
        reason: str = "Explicit owner approval",
        trust_level: TrustLevel = TrustLevel.OWNER,
    ) -> ApprovalRecord:
        if trust_level != TrustLevel.OWNER:
            raise PermissionError("Only the owner can grant approvals.")
        digest = compute_params_digest(action_name, target, scope, params)
        rec = ApprovalRecord(
            correlation_id=correlation_id,
            action_name=action_name,
            target=target,
            scope=scope,
            params_digest=digest,
            limit_inr=limit_inr,
            status="approved",
            reason=reason,
        )
        self._store.save_approval(rec)
        return rec
