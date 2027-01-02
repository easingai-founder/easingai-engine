"""Vendor-agnostic core types for adapters, cost-tier switching, streaming, MCP, webhooks, GraphRAG, and ingestion."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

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
    GRAPH_STORE = "graph_store"
    EMBEDDING = "embedding"
    RERANKER = "reranker"
    DOCUMENT_PARSER = "document_parser"
    AGENT_MEMORY = "agent_memory"
    INGEST_PIPELINE = "ingest_pipeline"
    THREAT_INTEL_EXPORT = "threat_intel_export"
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


class PricingTier(StrEnum):
    """Explicit provider cost class so free/self-hosted vs paid switching is never ambiguous."""

    FREE = "free"
    SELF_HOSTED = "self_hosted"
    FREEMIUM = "freemium"
    PAID = "paid"


class SwitchingMode(StrEnum):
    """Controls how AdapterRegistry shifts between free and priced providers."""

    STRICT_FREE = "strict_free"
    FREE_FIRST_WITH_CAP = "free_first_with_cap"
    PRICED_PREFERRED = "priced_preferred"


class CostProfile(BaseModel):
    """Structured pricing and quota metadata published by each adapter."""

    model_config = ConfigDict(frozen=True)
    pricing_tier: PricingTier
    estimated_cost_per_call_usd: float = Field(default=0.0, ge=0.0)
    billing_unit: str | None = Field(default=None, max_length=64)
    free_quota_description: str | None = Field(default=None, max_length=500)
    requires_api_key: bool = False
    currency: str = Field(default="USD", min_length=3, max_length=8)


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
    pricing_tier: PricingTier | None = None
    cost_profile: CostProfile | None = None
    requires_optional_extra: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)

    @property
    def effective_pricing_tier(self) -> PricingTier:
        """Resolve canonical pricing tier, keeping legacy ``paid`` flags compatible."""
        if self.cost_profile is not None:
            return self.cost_profile.pricing_tier
        if self.pricing_tier is not None:
            return self.pricing_tier
        return PricingTier.PAID if self.paid else PricingTier.FREE

    @property
    def effective_cost_usd(self) -> float:
        """Resolve estimated per-call USD cost from CostProfile or legacy field."""
        if self.cost_profile is not None:
            return max(self.estimated_cost_usd, self.cost_profile.estimated_cost_per_call_usd)
        return self.estimated_cost_usd

    @property
    def is_billable(self) -> bool:
        """Return True when the adapter is classified as paid or carries non-zero cost."""
        return (
            self.paid
            or self.effective_pricing_tier is PricingTier.PAID
            or self.effective_cost_usd > 0.0
        )


class SelectionDecision(BaseModel):
    """Auditable explanation of why a free or priced adapter was chosen."""

    model_config = ConfigDict(frozen=True)
    capability: AdapterCapability
    selected_adapter_id: str = Field(min_length=1, max_length=128)
    pricing_tier: PricingTier
    switching_mode: SwitchingMode
    estimated_cost_usd: float = Field(default=0.0, ge=0.0)
    reason: str = Field(min_length=1, max_length=500)
    switched_from: str | None = Field(default=None, max_length=128)
    budget_capped: bool = False
    decided_at: datetime = Field(default_factory=utc_now)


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


# ---------------------------------------------------------------------------
# Knowledge Graph, Bi-Temporal Edges & 4-Way Hybrid GraphRAG Contracts
# ---------------------------------------------------------------------------


class GraphNode(BaseModel):
    """Property graph node with bi-temporal validity metadata."""

    model_config = ConfigDict(frozen=True)
    node_id: str = Field(min_length=1, max_length=256)
    labels: list[str] = Field(min_length=1)
    properties: dict[str, Any] = Field(default_factory=dict)
    tenant_id: str = Field(default="default", min_length=1, max_length=128)
    observed_at: datetime = Field(default_factory=utc_now)
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @model_validator(mode="after")
    def validate_validity_window(self) -> GraphNode:
        """Reject an inverted or zero-length validity interval."""
        if self.valid_from is not None and self.valid_to is not None:
            if self.valid_to <= self.valid_from:
                raise ValueError("valid_to must be later than valid_from")
        return self


class GraphEdge(BaseModel):
    """Bi-temporal directed relationship preserving evidence lineage."""

    model_config = ConfigDict(frozen=True)
    edge_id: str = Field(min_length=1, max_length=256)
    relation: str = Field(min_length=1, max_length=128)
    source_id: str = Field(min_length=1, max_length=256)
    target_id: str = Field(min_length=1, max_length=256)
    properties: dict[str, Any] = Field(default_factory=dict)
    weight: float | None = Field(default=None, ge=0.0, le=1.0)
    tenant_id: str = Field(default="default", min_length=1, max_length=128)
    observed_at: datetime = Field(default_factory=utc_now)
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    evidence_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_validity_window(self) -> GraphEdge:
        """Reject an inverted or zero-length relationship validity interval."""
        if self.valid_from is not None and self.valid_to is not None:
            if self.valid_to <= self.valid_from:
                raise ValueError("valid_to must be later than valid_from")
        return self


class HybridSearchQuery(BaseModel):
    """Unified 4-way Hybrid GraphRAG query (BM25 + Vector + Graph + Rerank)."""

    model_config = ConfigDict(frozen=True)
    query_text: str = Field(min_length=1, max_length=4000)
    query_embedding: list[float] | None = None
    seed_entity_ids: list[str] = Field(default_factory=list)
    max_hops: int = Field(default=2, ge=0, le=4)
    top_k: int = Field(default=10, ge=1, le=100)
    use_lexical: bool = True
    use_vector: bool = True
    use_graph: bool = True
    use_reranker: bool = True
    as_of: datetime | None = None
    tenant_id: str = Field(default="default", min_length=1, max_length=128)


class HybridSearchHit(BaseModel):
    """Cited retrieval hit preserving provenance path and null-safe scores."""

    model_config = ConfigDict(frozen=True)
    item_id: str = Field(min_length=1, max_length=256)
    source_kind: str = Field(min_length=1, max_length=64)
    score: float | None = None
    rerank_score: float | None = None
    text: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    provenance_path: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Tiered Ingestion, Hierarchical Chunking & Transactional Outbox Contracts
# ---------------------------------------------------------------------------


class IngestTier(StrEnum):
    """Cost/latency routing tier for progressive multimodal analysis."""

    TIER_1_CPU_FAST = "tier_1_cpu_fast"
    TIER_2_LOCAL_ENRICH = "tier_2_local_enrich"
    TIER_3_ASYNC_HEAVY = "tier_3_async_heavy"


class ParsedChunk(BaseModel):
    """Hierarchical layout-aware chunk linked by content hash for delta updates."""

    model_config = ConfigDict(frozen=True)
    chunk_id: str = Field(min_length=1, max_length=256)
    parent_chunk_id: str | None = Field(default=None, max_length=256)
    section_path: str | None = Field(default=None, max_length=512)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    text: str = Field(min_length=1, max_length=50_000)
    page_number: int | None = Field(default=None, ge=1)
    bbox: dict[str, float] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class PresignedUploadRequest(BaseModel):
    """Direct-to-object-storage upload negotiation (keeps large media off API RAM)."""

    model_config = ConfigDict(frozen=True)
    filename: str = Field(min_length=1, max_length=255)
    mime_type: str | None = Field(default=None, max_length=128)
    byte_size: int | None = Field(default=None, ge=0)
    expected_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    modality: str = Field(min_length=1, max_length=32)


class PresignedUploadResponse(BaseModel):
    model_config = ConfigDict(frozen=True)
    upload_id: str = Field(min_length=1, max_length=128)
    storage_ref: str = Field(min_length=1, max_length=512)
    upload_url: str | None = Field(default=None, max_length=2048)
    method: str = Field(default="PUT", max_length=16)
    expires_at: datetime | None = None
    max_bytes: int | None = Field(default=None, ge=0)
    deduplicated: bool = False


class OutboxEvent(BaseModel):
    """Transactional outbox record ensuring reliable OLTP -> EventBus relay."""

    model_config = ConfigDict(frozen=True)
    outbox_id: str = Field(min_length=1, max_length=128)
    topic: str = Field(min_length=1, max_length=128)
    event: StreamEvent
    tenant_id: str = Field(default="default", min_length=1, max_length=128)
    created_at: datetime = Field(default_factory=utc_now)
    published_at: datetime | None = None
