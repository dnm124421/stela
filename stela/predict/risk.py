"""Deterministic deadline, sponsorship conflict, and disk-headroom risk analyzer."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from stela.config import StelaConfig
from stela.contracts import MemoryRecord
from stela.memory.store import StelaStore


class RiskPredictor:
    """Predicts operational blockers from verified local state and memory records."""

    def __init__(self, config: StelaConfig, store: StelaStore) -> None:
        self._config = config
        self._store = store

    def analyze(self, now: datetime | None = None, min_disk_gb: float = 20.0) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        ref_now = now or self._config.owner_now()

        # 1. Disk headroom risk for video recording/editing.
        disk = shutil.disk_usage(str(self._config.root_dir))
        free_gb = disk.free / 1024**3
        if free_gb < min_disk_gb:
            issues.append(
                {
                    "kind": "low_disk_space",
                    "severity": "high",
                    "evidence": f"Free disk space is {free_gb:.1f} GB (< {min_disk_gb:.1f} GB threshold).",
                    "proposed_solution": "Archive rendered footage or clear scratch caches before recording.",
                }
            )

        # 2. Check active deadline/deliverable/sponsor memory records for conflicts or overdue items.
        records: list[MemoryRecord] = self._store.search_memory("", limit=100, include_history=False)
        by_date: dict[str, list[MemoryRecord]] = {}
        for rec in records:
            due = rec.metadata.get("due_date")
            status = rec.metadata.get("status", "open")
            if due and status not in {"done", "published", "paid", "cancelled"}:
                by_date.setdefault(str(due), []).append(rec)
                try:
                    due_dt = datetime.fromisoformat(str(due))
                    if due_dt.tzinfo is None:
                        due_dt = due_dt.replace(tzinfo=ref_now.tzinfo)
                    if due_dt < ref_now:
                        issues.append(
                            {
                                "kind": "overdue_deliverable",
                                "severity": "high",
                                "affected": rec.title,
                                "due_date": due,
                                "confirmation_status": rec.confirmation_status.value,
                                "proposed_solution": f"Review '{rec.title}' immediately or reschedule dependent timeline.",
                            }
                        )
                except ValueError:
                    pass

            if rec.kind == "sponsor" and rec.metadata.get("pending_reply"):
                issues.append(
                    {
                        "kind": "sponsor_pending_reply",
                        "severity": "medium",
                        "affected": rec.title,
                        "confirmation_status": rec.confirmation_status.value,
                        "proposed_solution": f"Draft sponsor reply for '{rec.title}' (approval required before sending).",
                    }
                )

        for due_day, items in by_date.items():
            if len(items) > 1:
                issues.append(
                    {
                        "kind": "schedule_conflict",
                        "severity": "medium",
                        "due_date": due_day,
                        "affected": [i.title for i in items],
                        "proposed_solution": "Stagger upload/sponsor deliverables according to upload cadence.",
                    }
                )

        return issues
