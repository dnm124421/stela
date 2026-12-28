"""SQLite WAL + FTS5 durable state, relational entity graph, and memory continuity."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

from stela.contracts import (
    ApprovalRecord,
    AuditEntry,
    ConfirmationStatus,
    MemoryRecord,
    TaskRecord,
    TaskState,
    UsageRecord,
    new_id,
    utc_now_iso,
)


def _fts_safe_query(query: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_\u0900-\u097F]+", query.strip())
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"' for t in tokens[:12])


class StelaStore:
    """Thread-safe SQLite WAL store for MEMORY, CORTEX tasks, GUARDIAN audit/approvals, and CLOUD queue."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.execute("PRAGMA busy_timeout=5000;")
            self._init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS entities (
                entity_id TEXT PRIMARY KEY,
                entity_type TEXT NOT NULL,
                name TEXT NOT NULL,
                attributes_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS entity_links (
                link_id TEXT PRIMARY KEY,
                from_id TEXT NOT NULL,
                to_id TEXT NOT NULL,
                relation TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (from_id) REFERENCES entities(entity_id) ON DELETE CASCADE,
                FOREIGN KEY (to_id) REFERENCES entities(entity_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS memory_records (
                record_id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                subject_key TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                source TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                tz_name TEXT NOT NULL,
                confidence REAL NOT NULL,
                confirmation_status TEXT NOT NULL,
                affected_entities_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL,
                supersedes_id TEXT,
                superseded_by_id TEXT,
                deleted_at TEXT,
                metadata_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE INDEX IF NOT EXISTS idx_memory_subject_active
                ON memory_records(subject_key, deleted_at, superseded_by_id);

            CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
                record_id UNINDEXED,
                subject_key,
                title,
                content,
                kind
            );

            CREATE TABLE IF NOT EXISTS memory_corrections (
                correction_id TEXT PRIMARY KEY,
                old_record_id TEXT NOT NULL,
                new_record_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                corrected_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                correlation_id TEXT NOT NULL,
                objective TEXT NOT NULL,
                state TEXT NOT NULL,
                idempotency_key TEXT UNIQUE,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS approvals (
                approval_id TEXT PRIMARY KEY,
                correlation_id TEXT NOT NULL,
                action_name TEXT NOT NULL,
                target TEXT NOT NULL,
                scope TEXT NOT NULL,
                params_digest TEXT NOT NULL,
                limit_inr REAL NOT NULL,
                granted_by TEXT NOT NULL,
                status TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                audit_id TEXT PRIMARY KEY,
                correlation_id TEXT NOT NULL,
                task_id TEXT,
                trigger TEXT NOT NULL,
                objective TEXT NOT NULL,
                source_context TEXT NOT NULL,
                trust_level TEXT NOT NULL,
                permission_decision TEXT NOT NULL,
                operation TEXT NOT NULL,
                target TEXT NOT NULL,
                result TEXT NOT NULL,
                verification_evidence_json TEXT NOT NULL,
                failure_recovery_state TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS usage_ledger (
                usage_id TEXT PRIMARY KEY,
                correlation_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                input_units INTEGER NOT NULL,
                output_units INTEGER NOT NULL,
                estimated_cost_inr REAL NOT NULL,
                status TEXT NOT NULL,
                timestamp TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cloud_queue (
                job_id TEXT PRIMARY KEY,
                idempotency_key TEXT UNIQUE NOT NULL,
                job_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS system_flags (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    # ---------- Flags ----------
    def set_flag(self, key: str, value: Any) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO system_flags(key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json=excluded.value_json,
                    updated_at=excluded.updated_at
                """,
                (key, json.dumps(value), utc_now_iso()),
            )
            self._conn.commit()

    def get_flag(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._conn.execute("SELECT value_json FROM system_flags WHERE key=?", (key,)).fetchone()
            return json.loads(row["value_json"]) if row else default

    # ---------- Entities & Relationships ----------
    def upsert_entity(self, entity_id: str, entity_type: str, name: str, attributes: dict[str, Any] | None = None) -> dict[str, Any]:
        now = utc_now_iso()
        attrs = attributes or {}
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO entities(entity_id, entity_type, name, attributes_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(entity_id) DO UPDATE SET
                    entity_type=excluded.entity_type,
                    name=excluded.name,
                    attributes_json=excluded.attributes_json,
                    updated_at=excluded.updated_at
                """,
                (entity_id, entity_type, name, json.dumps(attrs), now, now),
            )
            self._conn.commit()
        return {"entity_id": entity_id, "entity_type": entity_type, "name": name, "attributes": attrs}

    def link_entities(self, from_id: str, to_id: str, relation: str, metadata: dict[str, Any] | None = None) -> str:
        link_id = new_id("lnk")
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO entity_links(link_id, from_id, to_id, relation, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (link_id, from_id, to_id, relation, json.dumps(metadata or {}), utc_now_iso()),
            )
            self._conn.commit()
        return link_id

    def get_entity_graph(self, entity_id: str) -> dict[str, Any] | None:
        with self._lock:
            ent = self._conn.execute("SELECT * FROM entities WHERE entity_id=?", (entity_id,)).fetchone()
            if not ent:
                return None
            links = self._conn.execute(
                """
                SELECT l.*, e.entity_type AS target_type, e.name AS target_name
                FROM entity_links l
                JOIN entities e ON e.entity_id = l.to_id
                WHERE l.from_id = ?
                UNION ALL
                SELECT l.*, e.entity_type AS target_type, e.name AS target_name
                FROM entity_links l
                JOIN entities e ON e.entity_id = l.from_id
                WHERE l.to_id = ?
                """,
                (entity_id, entity_id),
            ).fetchall()
            return {
                "entity_id": ent["entity_id"],
                "entity_type": ent["entity_type"],
                "name": ent["name"],
                "attributes": json.loads(ent["attributes_json"]),
                "links": [
                    {
                        "link_id": row["link_id"],
                        "from_id": row["from_id"],
                        "to_id": row["to_id"],
                        "relation": row["relation"],
                        "peer_type": row["target_type"],
                        "peer_name": row["target_name"],
                        "metadata": json.loads(row["metadata_json"]),
                    }
                    for row in links
                ],
            }

    # ---------- Memory Records & Corrections ----------
    def _row_to_memory(self, row: sqlite3.Row) -> MemoryRecord:
        return MemoryRecord(
            record_id=row["record_id"],
            kind=row["kind"],
            subject_key=row["subject_key"],
            title=row["title"],
            content=row["content"],
            source=row["source"],
            timestamp=row["timestamp"],
            tz_name=row["tz_name"],
            confidence=float(row["confidence"]),
            confirmation_status=ConfirmationStatus(row["confirmation_status"]),
            affected_entities=json.loads(row["affected_entities_json"]),
            updated_at=row["updated_at"],
            supersedes_id=row["supersedes_id"],
            superseded_by_id=row["superseded_by_id"],
            metadata=json.loads(row["metadata_json"]),
        )

    def find_active_by_subject(self, subject_key: str) -> list[MemoryRecord]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM memory_records
                WHERE subject_key = ? AND deleted_at IS NULL AND superseded_by_id IS NULL
                ORDER BY updated_at DESC
                """,
                (subject_key,),
            ).fetchall()
            return [self._row_to_memory(r) for r in rows]

    def save_memory(self, record: MemoryRecord, supersede_existing: bool = False) -> dict[str, Any]:
        """Store a memory record, flagging contradictions or superseding prior active records."""
        with self._lock:
            existing = self.find_active_by_subject(record.subject_key)
            contradictions = [
                r for r in existing
                if r.content.strip() != record.content.strip()
            ]
            if supersede_existing and existing:
                newest_old = existing[0]
                record.supersedes_id = newest_old.record_id
                for old in existing:
                    self._conn.execute(
                        "UPDATE memory_records SET superseded_by_id=?, updated_at=? WHERE record_id=?",
                        (record.record_id, utc_now_iso(), old.record_id),
                    )
                    self._conn.execute(
                        """
                        INSERT INTO memory_corrections(correction_id, old_record_id, new_record_id, reason, corrected_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (new_id("cor"), old.record_id, record.record_id, "superseded_on_save", utc_now_iso()),
                    )
                contradictions = []

            self._conn.execute(
                """
                INSERT INTO memory_records(
                    record_id, kind, subject_key, title, content, source, timestamp, tz_name,
                    confidence, confirmation_status, affected_entities_json, updated_at,
                    supersedes_id, superseded_by_id, deleted_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
                """,
                (
                    record.record_id,
                    record.kind,
                    record.subject_key,
                    record.title,
                    record.content,
                    record.source,
                    record.timestamp,
                    record.tz_name,
                    record.confidence,
                    record.confirmation_status.value,
                    json.dumps(record.affected_entities),
                    record.updated_at,
                    record.supersedes_id,
                    record.superseded_by_id,
                    json.dumps(record.metadata),
                ),
            )
            self._conn.execute(
                "INSERT INTO memory_fts(record_id, subject_key, title, content, kind) VALUES (?, ?, ?, ?, ?)",
                (record.record_id, record.subject_key, record.title, record.content, record.kind),
            )
            self._conn.commit()
            return {
                "record": record,
                "contradictions": [c.model_dump() for c in contradictions],
            }

    def correct_memory(
        self,
        subject_key: str,
        new_content: str,
        reason: str,
        source: str = "owner_correction",
        title: str | None = None,
    ) -> dict[str, Any]:
        """Replace active records for subject_key with a new confirmed record and log correction history."""
        with self._lock:
            existing = self.find_active_by_subject(subject_key)
            if not existing:
                raise KeyError(f"No active memory record found for subject_key={subject_key!r}")
            latest = existing[0]
            replacement = MemoryRecord(
                kind=latest.kind,
                subject_key=subject_key,
                title=title or latest.title,
                content=new_content,
                source=source,
                tz_name=latest.tz_name,
                confidence=1.0,
                confirmation_status=ConfirmationStatus.CONFIRMED,
                affected_entities=latest.affected_entities,
                supersedes_id=latest.record_id,
                metadata={**latest.metadata, "correction_reason": reason},
            )
            res = self.save_memory(replacement, supersede_existing=True)
            return {
                "new_record": res["record"],
                "superseded_ids": [r.record_id for r in existing],
                "reason": reason,
            }

    def search_memory(
        self,
        query: str,
        limit: int = 20,
        include_history: bool = False,
        only_confirmed: bool = False,
    ) -> list[MemoryRecord]:
        safe_q = _fts_safe_query(query)
        with self._lock:
            clauses = ["m.deleted_at IS NULL"]
            if not include_history:
                clauses.append("m.superseded_by_id IS NULL")
            if only_confirmed:
                clauses.append("m.confirmation_status = 'confirmed'")
            where_sql = " AND ".join(clauses)

            if safe_q:
                rows = self._conn.execute(
                    f"""
                    SELECT m.* FROM memory_records m
                    JOIN memory_fts f ON f.record_id = m.record_id
                    WHERE {where_sql} AND memory_fts MATCH ?
                    ORDER BY CASE WHEN m.confirmation_status='confirmed' THEN 0 ELSE 1 END, m.updated_at DESC
                    LIMIT ?
                    """,
                    (safe_q, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    f"""
                    SELECT m.* FROM memory_records m
                    WHERE {where_sql}
                    ORDER BY m.updated_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [self._row_to_memory(r) for r in rows]

    def inspect_memory(self, record_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM memory_records WHERE record_id=?", (record_id,)).fetchone()
            if not row:
                return None
            corr = self._conn.execute(
                "SELECT * FROM memory_corrections WHERE old_record_id=? OR new_record_id=?",
                (record_id, record_id),
            ).fetchall()
            return {
                "record": self._row_to_memory(row).model_dump(),
                "deleted_at": row["deleted_at"],
                "corrections": [dict(c) for c in corr],
            }

    def delete_memory(self, record_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE memory_records SET deleted_at=?, updated_at=? WHERE record_id=? AND deleted_at IS NULL",
                (utc_now_iso(), utc_now_iso(), record_id),
            )
            self._conn.execute("DELETE FROM memory_fts WHERE record_id=?", (record_id,))
            self._conn.commit()
            return cur.rowcount > 0

    def export_memory(self, include_deleted: bool = False) -> dict[str, Any]:
        with self._lock:
            sql = "SELECT * FROM memory_records" + ("" if include_deleted else " WHERE deleted_at IS NULL")
            recs = [self._row_to_memory(r).model_dump() for r in self._conn.execute(sql).fetchall()]
            ents = [dict(e) for e in self._conn.execute("SELECT * FROM entities").fetchall()]
            links = [dict(l) for l in self._conn.execute("SELECT * FROM entity_links").fetchall()]
            corrs = [dict(c) for c in self._conn.execute("SELECT * FROM memory_corrections").fetchall()]
            return {
                "exported_at": utc_now_iso(),
                "records": recs,
                "entities": ents,
                "entity_links": links,
                "corrections": corrs,
            }

    # ---------- Tasks ----------
    def save_task(self, task: TaskRecord) -> None:
        task.updated_at = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO tasks(task_id, correlation_id, objective, state, idempotency_key, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    state=excluded.state,
                    payload_json=excluded.payload_json,
                    updated_at=excluded.updated_at
                """,
                (
                    task.task_id,
                    task.correlation_id,
                    task.objective,
                    task.state.value,
                    task.idempotency_key,
                    task.model_dump_json(),
                    task.created_at,
                    task.updated_at,
                ),
            )
            self._conn.commit()

    def get_task(self, task_id: str) -> TaskRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT payload_json FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            return TaskRecord.model_validate_json(row["payload_json"]) if row else None

    def get_task_by_idempotency(self, key: str) -> TaskRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT payload_json FROM tasks WHERE idempotency_key=?", (key,)).fetchone()
            return TaskRecord.model_validate_json(row["payload_json"]) if row else None

    def list_tasks(self, state: TaskState | None = None, limit: int = 50) -> list[TaskRecord]:
        with self._lock:
            if state:
                rows = self._conn.execute(
                    "SELECT payload_json FROM tasks WHERE state=? ORDER BY updated_at DESC LIMIT ?",
                    (state.value, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT payload_json FROM tasks ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [TaskRecord.model_validate_json(r["payload_json"]) for r in rows]

    # ---------- Approvals & Audit ----------
    def save_approval(self, approval: ApprovalRecord) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO approvals(
                    approval_id, correlation_id, action_name, target, scope, params_digest,
                    limit_inr, granted_by, status, reason, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(approval_id) DO UPDATE SET
                    status=excluded.status,
                    reason=excluded.reason
                """,
                (
                    approval.approval_id,
                    approval.correlation_id,
                    approval.action_name,
                    approval.target,
                    approval.scope,
                    approval.params_digest,
                    approval.limit_inr,
                    approval.granted_by,
                    approval.status,
                    approval.reason,
                    approval.created_at,
                    approval.expires_at,
                ),
            )
            self._conn.commit()

    def get_approval(self, approval_id: str) -> ApprovalRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
            return ApprovalRecord.model_validate(dict(row)) if row else None

    def find_valid_approval(self, action_name: str, target: str, params_digest: str) -> ApprovalRecord | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM approvals
                WHERE action_name=? AND target=? AND params_digest=? AND status='approved'
                ORDER BY created_at DESC LIMIT 1
                """,
                (action_name, target, params_digest),
            ).fetchone()
            if not row:
                return None
            rec = ApprovalRecord.model_validate(dict(row))
            if rec.expires_at and rec.expires_at < utc_now_iso():
                self._conn.execute("UPDATE approvals SET status='expired' WHERE approval_id=?", (rec.approval_id,))
                self._conn.commit()
                return None
            return rec

    def append_audit(self, entry: AuditEntry) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO audit_log(
                    audit_id, correlation_id, task_id, trigger, objective, source_context,
                    trust_level, permission_decision, operation, target, result,
                    verification_evidence_json, failure_recovery_state, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.audit_id,
                    entry.correlation_id,
                    entry.task_id,
                    entry.trigger,
                    entry.objective,
                    entry.source_context,
                    entry.trust_level.value,
                    entry.permission_decision,
                    entry.operation,
                    entry.target,
                    entry.result,
                    json.dumps(entry.verification_evidence),
                    entry.failure_recovery_state,
                    entry.timestamp,
                ),
            )
            self._conn.commit()

    def list_audit(self, limit: int = 50, correlation_id: str | None = None) -> list[AuditEntry]:
        with self._lock:
            if correlation_id:
                rows = self._conn.execute(
                    "SELECT * FROM audit_log WHERE correlation_id=? ORDER BY timestamp DESC LIMIT ?",
                    (correlation_id, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            out: list[AuditEntry] = []
            for r in rows:
                d = dict(r)
                d["verification_evidence"] = json.loads(d.pop("verification_evidence_json"))
                out.append(AuditEntry.model_validate(d))
            return out

    # ---------- Budget / Usage Ledger ----------
    def record_usage(self, usage: UsageRecord) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO usage_ledger(
                    usage_id, correlation_id, provider, model, input_units,
                    output_units, estimated_cost_inr, status, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    usage.usage_id,
                    usage.correlation_id,
                    usage.provider,
                    usage.model,
                    usage.input_units,
                    usage.output_units,
                    usage.estimated_cost_inr,
                    usage.status,
                    usage.timestamp,
                ),
            )
            self._conn.commit()

    def total_spend_inr(self) -> float:
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(SUM(estimated_cost_inr), 0.0) AS total FROM usage_ledger WHERE status='recorded'"
            ).fetchone()
            return float(row["total"]) if row else 0.0

    # ---------- Cloud Offline Queue ----------
    def enqueue_cloud_job(self, idempotency_key: str, job_type: str, payload: dict[str, Any]) -> str:
        job_id = new_id("job")
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO cloud_queue(job_id, idempotency_key, job_type, payload_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'queued', ?, ?)
                ON CONFLICT(idempotency_key) DO NOTHING
                """,
                (job_id, idempotency_key, job_type, json.dumps(payload), now, now),
            )
            self._conn.commit()
        return job_id

    def list_cloud_jobs(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if status:
                rows = self._conn.execute("SELECT * FROM cloud_queue WHERE status=? ORDER BY created_at ASC", (status,)).fetchall()
            else:
                rows = self._conn.execute("SELECT * FROM cloud_queue ORDER BY created_at ASC").fetchall()
            return [{**dict(r), "payload": json.loads(r["payload_json"])} for r in rows]
