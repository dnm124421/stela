"""Typed contracts shared across STELA module boundaries."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class TaskState(str, Enum):
    QUEUED = "QUEUED"
    PLANNED = "PLANNED"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    SUCCEEDED = "SUCCEEDED"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class AutonomyMode(str, Enum):
    OBSERVER = "Observer"
    BALANCED = "Balanced"
    AUTONOMOUS = "Autonomous"


class DisciplineMode(str, Enum):
    DISABLED = "Disabled"
    GENTLE = "Gentle"
    CONTEXTUAL = "Contextual"
    AUTHORIZED_ENFORCEMENT = "Authorized Enforcement"


class ResourceProfile(str, Enum):
    ECO = "Eco"
    BALANCED = "Balanced"
    PERFORMANCE = "Performance"
    GAMING = "Gaming"
    RECORDING = "Recording"
    HEAVY_AI = "Heavy AI"


class ExecutionProfile(str, Enum):
    INTERACTIVE = "Interactive"
    OVERNIGHT = "Overnight"


class TrustLevel(str, Enum):
    OWNER = "owner"
    LOCAL_SYSTEM = "local_system"
    UNTRUSTED_EXTERNAL = "untrusted_external"


class ConfirmationStatus(str, Enum):
    CONFIRMED = "confirmed"
    EXTRACTED_SUGGESTION = "extracted_suggestion"
    ESTIMATE = "estimate"
    HYPOTHESIS = "hypothesis"


class RoutePath(str, Enum):
    FAST = "FAST_PATH"
    DEEP = "DEEP_PATH"


class ConnectorStatus(str, Enum):
    READY = "READY"
    UNCONFIGURED = "UNCONFIGURED"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    TRANSIENT_ERROR = "TRANSIENT_ERROR"
    UNAVAILABLE = "UNAVAILABLE"


class ActionRisk(str, Enum):
    READ_ONLY = "read_only"
    LOW_IMPACT_REVERSIBLE = "low_impact_reversible"
    CONSEQUENTIAL = "consequential"


class Event(BaseModel):
    event_id: str = Field(default_factory=lambda: new_id("evt"))
    correlation_id: str = Field(default_factory=lambda: new_id("cor"))
    kind: str
    source: str
    trust_level: TrustLevel = TrustLevel.LOCAL_SYSTEM
    timestamp: str = Field(default_factory=utc_now_iso)
    payload: dict[str, Any] = Field(default_factory=dict)
    dedupe_key: str | None = None


class TaskRecord(BaseModel):
    task_id: str = Field(default_factory=lambda: new_id("tsk"))
    correlation_id: str = Field(default_factory=lambda: new_id("cor"))
    objective: str
    trigger: str
    owner: str = "Owner"
    priority: int = 50
    route: RoutePath = RoutePath.FAST
    input_sources: list[str] = Field(default_factory=list)
    freshness: str = Field(default_factory=utc_now_iso)
    confidence: float = 1.0
    preconditions: list[str] = Field(default_factory=list)
    context_summary: str = ""
    resource_requirements: dict[str, Any] = Field(default_factory=dict)
    allowed_actions: list[str] = Field(default_factory=list)
    data_scope: str = "local"
    action_name: str = "noop"
    action_params: dict[str, Any] = Field(default_factory=dict)
    action_risk: ActionRisk = ActionRisk.READ_ONLY
    trust_level: TrustLevel = TrustLevel.OWNER
    approval_required: bool = False
    approval_id: str | None = None
    deadline_at: str | None = None
    timeout_s: float = 30.0
    max_retries: int = 1
    retry_count: int = 0
    cost_limit_inr: float = 0.0
    cancelled: bool = False
    expected_outputs: list[str] = Field(default_factory=list)
    verification_method: str = "deterministic_check"
    state: TaskState = TaskState.QUEUED
    result_evidence: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    recovery_actions: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    idempotency_key: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class ApprovalRecord(BaseModel):
    approval_id: str = Field(default_factory=lambda: new_id("apr"))
    correlation_id: str
    action_name: str
    target: str
    scope: str
    params_digest: str
    limit_inr: float = 0.0
    granted_by: str = "Owner"
    status: Literal["pending", "approved", "denied", "invalidated", "expired"] = "pending"
    reason: str = ""
    created_at: str = Field(default_factory=utc_now_iso)
    expires_at: str | None = None


class AuditEntry(BaseModel):
    audit_id: str = Field(default_factory=lambda: new_id("aud"))
    correlation_id: str
    task_id: str | None = None
    trigger: str
    objective: str
    source_context: str
    trust_level: TrustLevel
    permission_decision: Literal["allowed", "denied", "requires_approval", "halted_estop"]
    operation: str
    target: str
    result: str
    verification_evidence: dict[str, Any] = Field(default_factory=dict)
    failure_recovery_state: str = "none"
    timestamp: str = Field(default_factory=utc_now_iso)


class MemoryRecord(BaseModel):
    record_id: str = Field(default_factory=lambda: new_id("mem"))
    kind: Literal[
        "project",
        "video",
        "sponsor",
        "person",
        "task",
        "deliverable",
        "deadline",
        "file",
        "conversation",
        "decision",
        "payment",
        "workflow",
        "fact",
    ] = "decision"
    subject_key: str
    title: str
    content: str
    source: str
    timestamp: str = Field(default_factory=utc_now_iso)
    tz_name: str = "UTC"
    confidence: float = 1.0
    confirmation_status: ConfirmationStatus = ConfirmationStatus.CONFIRMED
    affected_entities: list[str] = Field(default_factory=list)
    updated_at: str = Field(default_factory=utc_now_iso)
    supersedes_id: str | None = None
    superseded_by_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class VisualCard(BaseModel):
    """Validated AVIE visual component schema (never executes raw HTML/JS)."""

    card_id: str = Field(default_factory=lambda: new_id("vis"))
    schema_type: Literal[
        "portrait",
        "product",
        "facts",
        "timeline",
        "tasks",
        "comparison",
        "chart",
        "map",
        "code",
        "highlight",
        "notification",
        "progress",
        "media",
    ]
    title: str
    subtitle: str | None = None
    items: list[dict[str, Any]] = Field(default_factory=list)
    source_attribution: str | None = None
    mode: str = "Ambient"
    motion_level: Literal[1, 2, 3, 4] = 1
    created_at: str = Field(default_factory=utc_now_iso)


class ConnectorHealth(BaseModel):
    name: str
    status: ConnectorStatus
    read_capabilities: list[str] = Field(default_factory=list)
    write_capabilities: list[str] = Field(default_factory=list)
    scopes: list[str] = Field(default_factory=list)
    last_sync_at: str | None = None
    rate_limit_note: str = ""
    cost_note: str = "INR 0"
    error: str | None = None
    recovery: str = ""


class UsageRecord(BaseModel):
    usage_id: str = Field(default_factory=lambda: new_id("use"))
    correlation_id: str
    provider: str
    model: str
    input_units: int = 0
    output_units: int = 0
    estimated_cost_inr: float = 0.0
    status: Literal["recorded", "blocked_budget", "blocked_quota"] = "recorded"
    timestamp: str = Field(default_factory=utc_now_iso)
