"""Tests for typed contracts, EventBus debouncing, and TaskManager lifecycle."""

import tempfile
import unittest
from pathlib import Path

from stela.contracts import Event, TaskRecord, TaskState
from stela.cortex.planner import TaskManager
from stela.events import EventBus
from stela.memory.store import StelaStore


class TestContractsAndTasks(unittest.TestCase):
    def test_event_bus_debounce_and_dispatch(self) -> None:
        bus = EventBus(max_queue=4, default_debounce_s=1.0)
        received: list[str] = []
        bus.subscribe("file.changed", lambda e: received.append(e.event_id))

        e1 = Event(kind="file.changed", source="watcher", dedupe_key="script.md")
        e2 = Event(kind="file.changed", source="watcher", dedupe_key="script.md")
        ok1, r1 = bus.publish(e1)
        ok2, r2 = bus.publish(e2)

        self.assertTrue(ok1)
        self.assertEqual(r1, "queued")
        self.assertFalse(ok2)
        self.assertEqual(r2, "debounced")

        dispatched = bus.dispatch_pending()
        self.assertEqual(len(dispatched), 1)
        self.assertEqual(received, [e1.event_id])

    def test_task_lifecycle_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = StelaStore(Path(tmp) / "test.db")
            try:
                mgr = TaskManager(store)
                t1 = TaskRecord(objective="Check status", trigger="test", idempotency_key="idem-1")
                created = mgr.create(t1)
                duplicate = mgr.create(TaskRecord(objective="Dup", trigger="test", idempotency_key="idem-1"))
                self.assertEqual(created.task_id, duplicate.task_id)

                mgr.transition(created, TaskState.PLANNED)
                mgr.transition(created, TaskState.RUNNING)
                mgr.transition(created, TaskState.VERIFYING)
                mgr.transition(created, TaskState.SUCCEEDED, evidence={"verified": True})

                loaded = store.get_task(created.task_id)
                self.assertIsNotNull(loaded) if hasattr(self, "assertIsNotNull") else self.assertIsNotNone(loaded)
                assert loaded is not None
                self.assertEqual(loaded.state, TaskState.SUCCEEDED)
                self.assertTrue(loaded.result_evidence["verified"])

                with self.assertRaises(ValueError):
                    mgr.transition(loaded, TaskState.RUNNING)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
