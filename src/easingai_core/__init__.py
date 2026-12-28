"""EasingAI Core — vendor-agnostic hexagonal kernel (ports, registry, streaming, webhooks).

Every capability in EasingAI (models, data connectors, OLTP/OLAP/vector storage,
object storage, event buses, agent orchestrators, speech I/O, telemetry, MCP,
webhooks, detectors, auth, and rate limiting) is defined as a Protocol port so
concrete providers can be swapped via configuration with zero core rewrites.
"""

from __future__ import annotations

from easingai_core.container import AdapterSelection, PlatformContainer
from easingai_core.ports import (
    AuthProviderPort,
    DataConnectorPort,
    EventBusPort,
    McpClientPort,
    McpServerPort,
    ModalityDetectorPort,
    ModelGatewayPort,
    ObjectStoragePort,
    OlapAnalyticsPort,
    OltpRepositoryPort,
    OrchestratorPort,
    RateLimiterPort,
    SpeechIOPort,
    TelemetryPort,
    VectorIndexPort,
    WebhookDispatcherPort,
)
from easingai_core.registry import AdapterNotFound, AdapterRegistry
from easingai_core.streaming import format_ndjson, format_sse, format_sse_comment
from easingai_core.types import (
    SCHEMA_VERSION,
    ActorContext,
    AdapterCapability,
    AdapterDescriptor,
    AdapterStatus,
    McpResourceSpec,
    McpToolCall,
    McpToolResult,
    McpToolSafetyTier,
    McpToolSpec,
    StreamEvent,
    StreamEventType,
    WebhookDeliveryAttempt,
    WebhookEnvelope,
    WebhookSubscription,
)
from easingai_core.webhooks import (
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    WebhookVerificationError,
    sign_webhook_payload,
    verify_webhook_signature,
)

__all__ = [
    "SCHEMA_VERSION",
    "SIGNATURE_HEADER",
    "TIMESTAMP_HEADER",
    "ActorContext",
    "AdapterCapability",
    "AdapterDescriptor",
    "AdapterNotFound",
    "AdapterRegistry",
    "AdapterSelection",
    "AdapterStatus",
    "AuthProviderPort",
    "DataConnectorPort",
    "EventBusPort",
    "McpClientPort",
    "McpResourceSpec",
    "McpServerPort",
    "McpToolCall",
    "McpToolResult",
    "McpToolSafetyTier",
    "McpToolSpec",
    "ModalityDetectorPort",
    "ModelGatewayPort",
    "ObjectStoragePort",
    "OlapAnalyticsPort",
    "OltpRepositoryPort",
    "OrchestratorPort",
    "PlatformContainer",
    "RateLimiterPort",
    "SpeechIOPort",
    "StreamEvent",
    "StreamEventType",
    "TelemetryPort",
    "VectorIndexPort",
    "WebhookDeliveryAttempt",
    "WebhookDispatcherPort",
    "WebhookEnvelope",
    "WebhookSubscription",
    "WebhookVerificationError",
    "format_ndjson",
    "format_sse",
    "format_sse_comment",
    "sign_webhook_payload",
    "verify_webhook_signature",
]
