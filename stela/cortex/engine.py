"""Main STELA operating loop orchestrator connecting all 12 modules."""

from __future__ import annotations

from typing import Any

from stela.avie.schemas import AvieManager
from stela.cloud.queue import CloudSyncQueue
from stela.config import StelaConfig, load_config, probe_environment
from stela.contracts import (
    ActionRisk,
    ConfirmationStatus,
    Event,
    MemoryRecord,
    TaskRecord,
    TaskState,
    TrustLevel,
    new_id,
)
from stela.control.executor import ControlExecutor
from stela.control.windows_uia import WindowsUiaBridge
from stela.cortex.planner import TaskManager
from stela.cortex.router import CortexRouter
from stela.discipline.engine import DisciplineEngine
from stela.events import EventBus
from stela.guardian.audit import AuditTrail
from stela.guardian.policy import GuardianPolicy
from stela.guardian.secrets import SecretVault
from stela.memory.store import StelaStore
from stela.nexus.registry import NexusRegistry
from stela.predict.risk import RiskPredictor
from stela.vision.context import VisionContext
from stela.voice.interface import VoiceRegistry


class StelaEngine:
    """Unified, launchable STELA runtime executing OBSERVE->UNDERSTAND->PREDICT->PLAN->AUTHORIZE->ACT->VERIFY->LEARN."""

    def __init__(self, config: StelaConfig | None = None) -> None:
        self.config = config or load_config()
        self.store = StelaStore(self.config.db_file)
        self.vault = SecretVault(dpapi_vault_path=self.config.data_folder / ".vault.dpapi.json")
        self.audit = AuditTrail(self.store, self.vault)
        self.guardian = GuardianPolicy(self.config, self.store, self.audit)
        self.events = EventBus()
        self.uia = WindowsUiaBridge(self.config.helper_exe_path)
        self.control = ControlExecutor(self.config, self.uia)
        self.vision = VisionContext(self.config, self.uia)
        self.avie = AvieManager(self.config)
        self.voice = VoiceRegistry(self.config, self.vault)
        self.discipline = DisciplineEngine(self.config)
        self.nexus = NexusRegistry(self.vault)
        self.predict = RiskPredictor(self.config, self.store)
        self.cloud = CloudSyncQueue(self.store)
        self.tasks = TaskManager(self.store)
        self.router = CortexRouter(self.config, self.store, self.nexus)

    def close(self) -> None:
        self.store.close()

    def execute_command(
        self,
        command_text: str,
        *,
        trigger: str = "cli_or_api",
        trust_level: TrustLevel = TrustLevel.OWNER,
        approval_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        correlation_id = new_id("cor")

        # 1. OBSERVE & publish event
        event = Event(
            correlation_id=correlation_id,
            kind="command.received",
            source=trigger,
            trust_level=trust_level,
            payload={"command": command_text},
        )
        self.events.publish(event, debounce_s=0.0)
        self.events.dispatch_pending(max_items=8)

        # 2. UNDERSTAND & ROUTE
        route = self.router.classify(command_text)

        # 3. PLAN
        task = TaskRecord(
            correlation_id=correlation_id,
            objective=route.objective,
            trigger=trigger,
            route=route.route,
            input_sources=[trigger],
            action_name=route.action_name,
            action_params=route.params,
            action_risk=route.action_risk,
            trust_level=trust_level,
            approval_required=(route.action_risk == ActionRisk.CONSEQUENTIAL),
            approval_id=approval_id,
            cost_limit_inr=self.config.budget.additional_spending_limit,
            idempotency_key=idempotency_key,
        )
        task = self.tasks.create(task)
        if task.state == TaskState.SUCCEEDED and idempotency_key:
            return {
                "ok": True,
                "idempotent_replay": True,
                "task": task.model_dump(),
                "route": route.route.value,
                "output": task.result_evidence,
            }

        self.tasks.transition(task, TaskState.PLANNED)

        # 4. AUTHORIZE (Guardian)
        decision = self.guardian.evaluate_task(task)
        if not decision.allowed:
            next_state = (
                TaskState.WAITING_FOR_APPROVAL
                if decision.decision == "requires_approval"
                else TaskState.BLOCKED
            )
            self.tasks.transition(task, next_state, error=decision.reason)
            self.audit.record(
                correlation_id=correlation_id,
                task_id=task.task_id,
                trigger=trigger,
                objective=task.objective,
                source_context=trigger,
                trust_level=trust_level,
                permission_decision=decision.decision,
                operation=task.action_name,
                target=str(task.action_params.get("target") or task.data_scope),
                result="blocked",
                verification_evidence={"reason": decision.reason},
            )
            return {
                "ok": False,
                "task": task.model_dump(),
                "route": route.route.value,
                "decision": decision.decision,
                "error": decision.reason,
            }

        # 5. ACT & VERIFY
        self.tasks.transition(task, TaskState.RUNNING)
        cancel_ev = self.tasks.cancel_event_for(task.task_id)
        try:
            ok, output, err = self._dispatch_action(task, route, cancel_ev)
        except Exception as exc:
            ok, output, err = False, {"exception": str(exc)}, str(exc)

        if cancel_ev.is_set() and task.action_name != "emergency_stop":
            self.tasks.transition(task, TaskState.CANCELLED, error="cancelled_during_execution")
            return {"ok": False, "task": task.model_dump(), "route": route.route.value, "error": "cancelled"}

        self.tasks.transition(task, TaskState.VERIFYING, evidence=output)
        if ok:
            self.tasks.transition(task, TaskState.SUCCEEDED, evidence=output)
        else:
            self.tasks.transition(task, TaskState.FAILED, evidence=output, error=err or "execution_failed")

        # 6. AUDIT & LEARN
        self.audit.record(
            correlation_id=correlation_id,
            task_id=task.task_id,
            trigger=trigger,
            objective=task.objective,
            source_context=trigger,
            trust_level=trust_level,
            permission_decision="allowed",
            operation=task.action_name,
            target=str(task.action_params.get("target") or task.data_scope),
            result="succeeded" if ok else "failed",
            verification_evidence=output,
            failure_recovery_state="none" if ok else "recorded_failure",
        )

        return {
            "ok": ok,
            "task": task.model_dump(),
            "route": route.route.value,
            "output": output,
            "error": err,
        }

    def _dispatch_action(self, task: TaskRecord, route: Any, cancel_ev: Any) -> tuple[bool, dict[str, Any], str | None]:
        act = task.action_name
        p = task.action_params

        if act == "emergency_stop":
            self.guardian.trigger_emergency_stop("Owner/CLI emergency stop", task.correlation_id)
            cancelled_tasks = self.tasks.cancel_all_active("emergency_stop")
            killed_pids = self.control.emergency_abort_spawned()
            return True, {
                "emergency_stop": True,
                "cancelled_tasks": cancelled_tasks,
                "terminated_pids": killed_pids,
            }, None

        if act == "system_status":
            env = probe_environment(self.config)
            monitors = self.uia.monitors() if self.uia.available else {"ok": False, "error": "uia_unavailable"}
            return True, {
                "environment": env,
                "monitors": monitors,
                "autonomy_mode": self.config.modes.autonomy.value,
                "discipline_mode": self.config.modes.discipline.value,
                "resource_profile": self.config.modes.resource_profile.value,
                "emergency_stop": self.guardian.emergency_stopped,
                "budget": {
                    "limit_inr": self.config.budget.additional_spending_limit,
                    "spent_inr": self.store.total_spend_inr(),
                },
                "avie": self.avie.active_state(),
                "voice": self.voice.status(),
            }, None

        if act == "disk_check":
            env = probe_environment(self.config)
            risks = [r for r in self.predict.analyze() if r["kind"] == "low_disk_space"]
            return True, {
                "disk_free_gb": env["disk_free_gb"],
                "disk_total_gb": env["disk_total_gb"],
                "risks": risks,
            }, None

        if act == "foreground_inspect":
            ctx = self.vision.snapshot_context()
            ok = bool(ctx.get("permitted") and ctx.get("foreground", {}).get("ok"))
            return ok, ctx, None if ok else ctx.get("reason") or ctx.get("foreground", {}).get("error")

        if act == "connectors_status":
            return True, {"connectors": [c.model_dump() for c in self.nexus.snapshot()]}, None

        if act == "audit_list":
            return True, {"audit": [a.model_dump() for a in self.audit.recent(limit=20)]}, None

        if act == "daily_briefing":
            now = self.config.owner_now()
            window = self.discipline.current_window(now)
            risks = self.predict.analyze(now=now)
            memories = self.store.search_memory("", limit=10, only_confirmed=True)
            card = self.avie.build_card(
                schema_type="tasks",
                title="Daily Briefing",
                subtitle=f"{now.strftime('%Y-%m-%d %H:%M %Z')} | Window: {window}",
                items=[
                    {"kind": "risk", **r} for r in risks
                ] + [
                    {"kind": "confirmed_memory", "title": m.title, "content": m.content} for m in memories[:5]
                ],
                source_attribution="local_verified_state",
                mode="Mission",
                motion_level=2,
            )
            return True, {
                "owner_time": now.isoformat(),
                "routine_window": window,
                "risks": risks,
                "confirmed_commitments": [m.model_dump() for m in memories[:5]],
                "connectors": [c.model_dump() for c in self.nexus.snapshot()],
                "visual_card": card.model_dump(),
            }, None

        if act == "awaken_mode":
            res = self.avie.set_awakening_mode(p.get("mode"))
            return bool(res.get("ok")), res, res.get("error")

        if act == "awaken_next":
            res = self.avie.next_awakening_mode()
            return bool(res.get("ok")), res, res.get("error")

        if act == "memory_save":
            rec = MemoryRecord(
                kind="decision",
                subject_key=p["subject_key"],
                title=p["subject_key"],
                content=p["content"],
                source="owner_command",
                tz_name=self.config.owner.timezone,
                confirmation_status=ConfirmationStatus.CONFIRMED,
            )
            saved = self.store.save_memory(rec, supersede_existing=False)
            return True, {
                "saved": saved["record"].model_dump(),
                "contradictions": saved["contradictions"],
            }, None

        if act == "memory_correct":
            try:
                corr = self.store.correct_memory(
                    subject_key=p["subject_key"],
                    new_content=p["content"],
                    reason="owner_explicit_correction",
                )
                return True, {
                    "corrected": corr["new_record"].model_dump(),
                    "superseded_ids": corr["superseded_ids"],
                }, None
            except KeyError as exc:
                return False, {"subject_key": p["subject_key"]}, str(exc)

        if act == "memory_search":
            hits = self.store.search_memory(p["query"], limit=20)
            return True, {"count": len(hits), "records": [h.model_dump() for h in hits]}, None

        if act == "open_app":
            res = self.control.launch_allowlisted_app(p["target"], cancel_event=cancel_ev)
            return res.ok, res.evidence, res.error

        if act == "open_folder":
            res = self.control.open_safe_folder(p["target"])
            return res.ok, res.evidence, res.error

        if act == "deep_reason":
            allowed_budget, msg = self.router.check_and_record_provider_budget(
                correlation_id=task.correlation_id,
                provider=route.provider,
                model=route.model,
                estimated_cost_inr=route.estimated_cost_inr,
            )
            if not allowed_budget:
                return False, {"budget_status": msg}, msg
            return True, {
                "provider": route.provider,
                "model": route.model,
                "degraded": bool(route.degraded_reason),
                "degraded_reason": route.degraded_reason,
                "response": (
                    "Remote deep reasoning provider is not configured within INR 0 limit yet. "
                    "Use Fast Path commands ('status', 'daily plan', 'remember: key = value', 'open notepad') "
                    "or configure a verified free-tier Gemini API key in Guardian Vault."
                ),
            }, None

        return False, {"action": act}, f"Unsupported action: {act}"
