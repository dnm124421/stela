"""Offline desktop queue and idempotent cloud continuity contracts."""

from __future__ import annotations

from typing import Any

from stela.memory.store import StelaStore


class CloudSyncQueue:
    """Queues desktop-bound work idempotently while remote or offline."""

    def __init__(self, store: StelaStore) -> None:
        self._store = store

    def enqueue(self, idempotency_key: str, job_type: str, payload: dict[str, Any]) -> str:
        return self._store.enqueue_cloud_job(idempotency_key=idempotency_key, job_type=job_type, payload=payload)

    def pending(self) -> list[dict[str, Any]]:
        return self._store.list_cloud_jobs(status="queued")
