"""Correlation-traced audit logger with automatic credential redaction."""

from __future__ import annotations

from typing import Any

from stela.contracts import AuditEntry, TrustLevel
from stela.guardian.secrets import SecretVault, redact_mapping, redact_secrets
from stela.memory.store import StelaStore


class AuditTrail:
    """Persists security-reviewed audit records without exposing secrets."""

    def __init__(self, store: StelaStore, vault: SecretVault | None = None) -> None:
        self._store = store
        self._vault = vault

    def record(
        self,
        *,
        correlation_id: str,
        task_id: str | None,
        trigger: str,
        objective: str,
        source_context: str,
        trust_level: TrustLevel,
        permission_decision: str,
        operation: str,
        target: str,
        result: str,
        verification_evidence: dict[str, Any] | None = None,
        failure_recovery_state: str = "none",
    ) -> AuditEntry:
        secrets = self._vault.known_secrets if self._vault else None
        entry = AuditEntry(
            correlation_id=correlation_id,
            task_id=task_id,
            trigger=trigger,
            objective=redact_secrets(objective, secrets),
            source_context=redact_secrets(source_context, secrets),
            trust_level=trust_level,
            permission_decision=permission_decision,  # type: ignore[arg-type]
            operation=operation,
            target=redact_secrets(target, secrets),
            result=redact_secrets(result, secrets),
            verification_evidence=redact_mapping(verification_evidence or {}, secrets),
            failure_recovery_state=failure_recovery_state,
        )
        self._store.append_audit(entry)
        return entry

    def recent(self, limit: int = 50, correlation_id: str | None = None) -> list[AuditEntry]:
        return self._store.list_audit(limit=limit, correlation_id=correlation_id)
