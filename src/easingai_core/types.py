"""Vendor-agnostic core types for streaming, MCP, webhooks, auth context, and adapters."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

SCHEMA_VERSION = "1.0"


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class AdapterCapability(StrEnum):
    MODEL_GATEWAY = "model_gateway"
    DATA_CONNECTOR = "data_connector"
    OLTP_STORAGE = "oltp_storage"
    OLAP_ANALYTICS = "olap_analytics"
    VECTOR_INDEX = "vector_index"
    OBJECT_STORAGE = "object_storage"
    EVENT_BUS = "event_bus"
    ORCHESTRATOR = "orchestrator"
    SPEECH_IO = "speech_io"
    TELEMETRY = "telemetry"
    MODALITY_DETECTOR = "modality_detector"
    WEBHOOK_DISPATCHER = "webhook_dispatcher"
    MCP_SERVER = "mcp_server"
    MCP_CLIENT = "mcp_client"
    AUTH_PROVIDER = "auth_provider"
    RATE_LIMITER = "rate_limiter"


class AdapterStatus(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    DEGRADED = "degraded"
    DISABLED = "disabled"


class AdapterDescriptor(BaseModel):
    """Self-describing metadata published by every pluggable adapter."""

    model_config = ConfigDict(frozen=True)
    adapter_id: str = Field(min_length=1, max_length=128)
    capability: AdapterCapability
    display_name: str = Field(min_length=1, max_length=200)
    status: AdapterStatus
    provider: str | None = Field(default=None, max_length=128)
    version: str | None = Field(default=None, max_length=64)
    supports_streaming: bool = False
    paid: bool = False
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    requires_optional_extra: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)


class ActorContext(BaseModel):
    """Identity and tenant boundary passed into every port call from day one."""

    model_config = ConfigDict(frozen=True)
    tenant_id: str = Field(default="default", min_length=1, max_length=128)
    actor_id: str | None = Field(default=None, max_length=128)
    roles: list[str] = Field(default_factory=list)
    auth_method: str | None = Field(default=None, max_length=64)
    request_id: str | None = Field(default=None, max_length=128)
    trace_id: str | None = Field(default=None, max_length=128)


class StreamEventType(StrEnum):
    STARTED = "started"
    PROGRESS = "progress"
    TOKEN = "token"
    TRANSCRIPT_PARTIAL = "transcript_partial"
    TRANSCRIPT_FINAL = "transcript_final"
    DETECTOR_SIGNAL = "detector_signal"
    EVIDENCE_ITEM = "evidence_item"
    CORRELATION_LINK = "correlation_link"
    RISK_ASSESSMENT = "risk_assessment"
    HITL_REQUIRED = "hitl_required"
    HEARTBEAT = "heartbeat"
    WARNING = "warning"
    ERROR = "error"
    COMPLETED = "completed"


class StreamEvent(BaseModel):
    """Unified versioned event envelope for SSE, NDJSON, WebSocket, and EventBus."""

    model_config = ConfigDict(frozen=True)
    schema_version: str = SCHEMA_VERSION
    event_id: str = Field(min_length=1, max_length=128)
    sequence: int = Field(ge=0)
    event_type: StreamEventType
    timestamp: datetime = Field(default_factory=utc_now)
    trace_id: str | None = Field(default=None, max_length=128)
    tenant_id: str = Field(default="default", min_length=1, max_length=128)
    case_id: str | None = Field(default=None, max_length=128)
    source: str | None = Field(default=None, max_length=128)
    payload: dict[str, Any] = Field(default_factory=dict)
    is_terminal: bool = False
    error_code: str | None = Field(default=None, max_length=128)


class McpToolSafetyTier(StrEnum):
    READ_ONLY = "read_only"
    ANALYZE = "analyze"
    MUTATING = "mutating"
    HITL_GATED = "hitl_gated"


class McpToolSpec(BaseModel):
    """Declarative MCP tool manifest entry with explicit safety & cost tier."""

    model_config = ConfigDict(frozen=True)
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(min_length=1, max_length=1000)
    safety_tier: McpToolSafetyTier
    supports_streaming: bool = False
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    required_roles: list[str] = Field(default_factory=list)


class McpResourceSpec(BaseModel):
    """Declarative MCP resource entry."""

    model_config = ConfigDict(frozen=True)
    uri_template: str = Field(min_length=1, max_length=256)
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(min_length=1, max_length=1000)
    mime_type: str = Field(default="application/json", max_length=128)


class McpToolCall(BaseModel):
    model_config = ConfigDict(frozen=True)
    tool_name: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)
    actor: ActorContext = Field(default_factory=ActorContext)
    idempotency_key: str | None = Field(default=None, max_length=128)


class McpToolResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    tool_name: str
    ok: bool
    content: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    trace_id: str | None = None


class WebhookSubscription(BaseModel):
    """Outbound webhook registration metadata (secret ref only — never plaintext secrets)."""

    model_config = ConfigDict(frozen=True)
    subscription_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(default="default", min_length=1, max_length=128)
    target_url: HttpUrl
    event_types: list[str] = Field(min_length=1)
    enabled: bool = True
    secret_ref: str | None = Field(
        default=None,
        max_length=256,
        description="Name/URI of server-side secret manager entry (never raw secret).",
    )
    created_at: datetime = Field(default_factory=utc_now)


class WebhookEnvelope(BaseModel):
    """Signed event payload delivered to or received from external webhooks."""

    model_config = ConfigDict(frozen=True)
    schema_version: str = SCHEMA_VERSION
    event_id: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(default="default", min_length=1, max_length=128)
    source: str = Field(min_length=1, max_length=128)
    occurred_at: datetime = Field(default_factory=utc_now)
    idempotency_key: str | None = Field(default=None, max_length=128)
    payload: dict[str, Any] = Field(default_factory=dict)


class WebhookDeliveryAttempt(BaseModel):
    model_config = ConfigDict(frozen=True)
    delivery_id: str
    subscription_id: str
    event_id: str
    attempt_number: int = Field(ge=1)
    status_code: int | None = None
    succeeded: bool
    latency_ms: float | None = Field(default=None, ge=0.0)
    error_code: str | None = None
    next_retry_at: datetime | None = None
    attempted_at: datetime = Field(default_factory=utc_now)
