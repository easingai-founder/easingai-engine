"""Pure Protocol ports for EasingAI's Hexagonal (Ports & Adapters) architecture.

Rules:
- Zero imports from vendor SDKs (no anthropic, openai, google, langgraph, clickhouse, etc.).
- Every port publishes ``descriptor: AdapterDescriptor`` so runtime discovery,
  ``$0`` spend checks, and ``GET /v1/*/adapters`` work uniformly across all providers.
- Streaming-first: model, orchestrator, speech, and detector ports expose async stream
  contracts returning unified ``StreamEvent`` or chunk iterators.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from typing import Any, Protocol, runtime_checkable

from easingai_core.types import (
    ActorContext,
    AdapterDescriptor,
    McpResourceSpec,
    McpToolCall,
    McpToolResult,
    McpToolSpec,
    StreamEvent,
    WebhookDeliveryAttempt,
    WebhookEnvelope,
    WebhookSubscription,
)


@runtime_checkable
class AdapterPort(Protocol):
    """Base contract implemented by every swappable provider adapter."""

    @property
    def descriptor(self) -> AdapterDescriptor: ...


@runtime_checkable
class ModelGatewayPort(AdapterPort, Protocol):
    """Unified LLM port (LiteLLM, OpenRouter, Claude/Gemini/OpenAI SDKs, Ollama)."""

    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        actor: ActorContext | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]: ...

    def stream_generate(
        self,
        *,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        actor: ActorContext | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[StreamEvent]: ...


@runtime_checkable
class DataConnectorPort(AdapterPort, Protocol):
    """External data/search/fetch/threat-intel connector (TinyFish, AIsa, Exa, feeds)."""

    async def query(
        self,
        *,
        operation: str,
        params: Mapping[str, Any],
        actor: ActorContext | None = None,
    ) -> dict[str, Any]: ...


@runtime_checkable
class OltpRepositoryPort(AdapterPort, Protocol):
    """Transactional OLTP store (SQLite, PostgreSQL/Supabase, SQL Server)."""

    async def put(
        self,
        *,
        collection: str,
        record_id: str,
        payload: Mapping[str, Any],
        tenant_id: str = "default",
    ) -> None: ...

    async def get(
        self,
        *,
        collection: str,
        record_id: str,
        tenant_id: str = "default",
    ) -> dict[str, Any] | None: ...

    async def list_records(
        self,
        *,
        collection: str,
        filters: Mapping[str, Any] | None = None,
        tenant_id: str = "default",
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]: ...

    async def append_audit(
        self,
        *,
        stream: str,
        entry: Mapping[str, Any],
        tenant_id: str = "default",
    ) -> None: ...


@runtime_checkable
class OlapAnalyticsPort(AdapterPort, Protocol):
    """Analytical OLAP store (DuckDB/Parquet, ClickHouse, BigQuery)."""

    async def ingest_events(
        self,
        *,
        table: str,
        rows: Sequence[Mapping[str, Any]],
        tenant_id: str = "default",
    ) -> int: ...

    async def query_rows(
        self,
        *,
        query_name: str,
        params: Mapping[str, Any] | None = None,
        tenant_id: str = "default",
    ) -> list[dict[str, Any]]: ...


@runtime_checkable
class VectorIndexPort(AdapterPort, Protocol):
    """Vector/hybrid retrieval port for RAG (FTS5/numpy, pgvector, Qdrant)."""

    async def upsert(
        self,
        *,
        namespace: str,
        item_id: str,
        text: str,
        embedding: Sequence[float] | None = None,
        metadata: Mapping[str, Any] | None = None,
        tenant_id: str = "default",
    ) -> None: ...

    async def search(
        self,
        *,
        namespace: str,
        query_text: str,
        query_embedding: Sequence[float] | None = None,
        top_k: int = 10,
        tenant_id: str = "default",
    ) -> list[dict[str, Any]]: ...


@runtime_checkable
class ObjectStoragePort(AdapterPort, Protocol):
    """Content-addressed artifact blob storage (local SHA-256 FS, GCS, Supabase Storage, S3)."""

    async def put_bytes(
        self,
        *,
        sha256: str,
        data: bytes,
        content_type: str | None = None,
        tenant_id: str = "default",
    ) -> str: ...

    async def get_bytes(self, *, storage_ref: str, tenant_id: str = "default") -> bytes: ...

    async def delete(self, *, storage_ref: str, tenant_id: str = "default") -> bool: ...


@runtime_checkable
class EventBusPort(AdapterPort, Protocol):
    """Async event bus (in-process queue, GCP Pub/Sub, Redis Streams, NATS)."""

    async def publish(self, *, topic: str, event: StreamEvent) -> str: ...

    def subscribe(
        self,
        *,
        topic: str,
        subscription_name: str | None = None,
    ) -> AsyncIterator[StreamEvent]: ...


@runtime_checkable
class OrchestratorPort(AdapterPort, Protocol):
    """Streaming agent/workflow runner (state machine, LangGraph, Google ADK, Claude/OpenAI SDK)."""

    def run_stream(
        self,
        *,
        workflow_id: str,
        inputs: Mapping[str, Any],
        actor: ActorContext | None = None,
        max_steps: int = 12,
        budget_usd: float = 0.0,
    ) -> AsyncIterator[StreamEvent]: ...


@runtime_checkable
class SpeechIOPort(AdapterPort, Protocol):
    """Hands-free voice UI port (Web Speech, faster-whisper, Deepgram, Wispr-compatible)."""

    def stream_transcribe(
        self,
        *,
        audio_chunks: AsyncIterator[bytes],
        sample_rate_hz: int | None = None,
        language: str | None = None,
        actor: ActorContext | None = None,
    ) -> AsyncIterator[StreamEvent]: ...

    def stream_synthesize(
        self,
        *,
        text: str,
        voice_id: str | None = None,
        actor: ActorContext | None = None,
    ) -> AsyncIterator[bytes]: ...


@runtime_checkable
class TelemetryPort(AdapterPort, Protocol):
    """Single OpenTelemetry-aligned observability port (JSON stdout, Langfuse, GCP Trace, OTLP)."""

    def emit_event(self, *, name: str, attributes: Mapping[str, Any]) -> None: ...

    def record_metric(
        self,
        *,
        name: str,
        value: float,
        attributes: Mapping[str, Any] | None = None,
    ) -> None: ...


@runtime_checkable
class ModalityDetectorPort(AdapterPort, Protocol):
    """Pluggable threat detector port (CPU baseline or optional ML/GPU adapter)."""

    def analyze_stream(
        self,
        *,
        case_id: str,
        artifact: Mapping[str, Any],
        actor: ActorContext | None = None,
    ) -> AsyncIterator[StreamEvent]: ...


@runtime_checkable
class WebhookDispatcherPort(AdapterPort, Protocol):
    """Outbound signed webhook delivery port with retries and DLQ."""

    async def dispatch(
        self,
        *,
        subscription: WebhookSubscription,
        envelope: WebhookEnvelope,
    ) -> WebhookDeliveryAttempt: ...


@runtime_checkable
class McpServerPort(AdapterPort, Protocol):
    """Expose EasingAI capabilities as typed MCP tools & resources."""

    def list_tools(self) -> list[McpToolSpec]: ...

    def list_resources(self) -> list[McpResourceSpec]: ...

    async def invoke_tool(self, call: McpToolCall) -> McpToolResult: ...


@runtime_checkable
class McpClientPort(AdapterPort, Protocol):
    """Consume external MCP servers behind spend, allowlist, and circuit-breaker guards."""

    async def list_remote_tools(self, *, server_id: str) -> list[McpToolSpec]: ...

    async def call_remote_tool(
        self,
        *,
        server_id: str,
        call: McpToolCall,
    ) -> McpToolResult: ...


@runtime_checkable
class AuthProviderPort(AdapterPort, Protocol):
    """Swappable auth provider (shared API key, OIDC/JWT, Auth0, Supabase Auth, IAP)."""

    async def authenticate(self, *, headers: Mapping[str, str]) -> ActorContext | None: ...


@runtime_checkable
class RateLimiterPort(AdapterPort, Protocol):
    """Swappable quota/rate limiter (in-memory token bucket, Redis, API Gateway)."""

    async def allow(self, *, key: str, cost: int = 1) -> bool: ...
