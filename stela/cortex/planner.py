"""Explicit durable task state machine with idempotency and cancellation."""

from __future__ import annotations

import threading
from typing import Any

from stela.contracts import TaskRecord, TaskState
from stela.memory.store import StelaStore

VALID_TRANSITIONS: dict[TaskState, set[TaskState]] = {
    TaskState.QUEUED: {TaskState.PLANNED, TaskState.CANCELLED, TaskState.BLOCKED, TaskState.FAILED},
    TaskState.PLANNED: {TaskState.WAITING_FOR_APPROVAL, TaskState.RUNNING, TaskState.CANCELLED, TaskState.BLOCKED, TaskState.FAILED},
    TaskState.WAITING_FOR_APPROVAL: {TaskState.RUNNING, TaskState.CANCELLED, TaskState.BLOCKED, TaskState.FAILED},
    TaskState.RUNNING: {TaskState.VERIFYING, TaskState.CANCELLED, TaskState.BLOCKED, TaskState.FAILED},
    TaskState.VERIFYING: {TaskState.SUCCEEDED, TaskState.FAILED, TaskState.CANCELLED},
    TaskState.SUCCEEDED: set(),
    TaskState.BLOCKED: {TaskState.PLANNED, TaskState.CANCELLED},
    TaskState.FAILED: {TaskState.QUEUED, TaskState.CANCELLED},
    TaskState.CANCELLED: set(),
}


class TaskManager:
    """Manages persistent task lifecycle transitions and active cancellation flags."""

    def __init__(self, store: StelaStore) -> None:
        self._store = store
        self._cancel_events: dict[str, threading.Event] = {}
        self._lock = threading.RLock()

    def create(self, task: TaskRecord) -> TaskRecord:
        if task.idempotency_key:
            existing = self._store.get_task_by_idempotency(task.idempotency_key)
            if existing is not None:
                return existing
        self._store.save_task(task)
        with self._lock:
            self._cancel_events[task.task_id] = threading.Event()
        return task

    def cancel_event_for(self, task_id: str) -> threading.Event:
        with self._lock:
            ev = self._cancel_events.get(task_id)
            if ev is None:
                ev = threading.Event()
                self._cancel_events[task_id] = ev
            return ev

    def transition(
        self,
        task: TaskRecord,
        next_state: TaskState,
        *,
        evidence: dict[str, Any] | None = None,
        error: str | None = None,
        recovery_actions: list[str] | None = None,
    ) -> TaskRecord:
        if task.state != next_state:
            allowed = VALID_TRANSITIONS.get(task.state, set())
            if next_state not in allowed:
                raise ValueError(f"Invalid task state transition: {task.state.value} -> {next_state.value}")
            task.state = next_state
        if evidence is not None:
            task.result_evidence = {**task.result_evidence, **evidence}
        if error is not None:
            task.error = error
        if recovery_actions is not None:
            task.recovery_actions = recovery_actions
        if next_state == TaskState.CANCELLED:
            task.cancelled = True
            self.cancel_event_for(task.task_id).set()
        self._store.save_task(task)
        return task

    def cancel_all_active(self, reason: str = "emergency_stop") -> list[str]:
        cancelled_ids: list[str] = []
        active_states = (
            TaskState.QUEUED,
            TaskState.PLANNED,
            TaskState.WAITING_FOR_APPROVAL,
            TaskState.RUNNING,
            TaskState.VERIFYING,
        )
        for state in active_states:
            for t in self._store.list_tasks(state=state, limit=100):
                self.cancel_event_for(t.task_id).set()
                self.transition(t, TaskState.CANCELLED, error=reason)
                cancelled_ids.append(t.task_id)
        return cancelled_ids
