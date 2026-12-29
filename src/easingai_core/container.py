"""Environment-driven composition root selecting adapters without hardwiring vendors."""

from __future__ import annotations

import os
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict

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
from easingai_core.registry import AdapterRegistry
from easingai_core.types import AdapterCapability, AdapterDescriptor


class AdapterSelection(BaseModel):
    """Env-driven provider selection; defaults strictly to zero-cost local adapters."""

    model_config = ConfigDict(frozen=True)
    model_gateway: str = "none"
    data_connector: str = "demo-empty"
    oltp_storage: str = "sqlite"
    olap_analytics: str = "duckdb"
    vector_index: str = "none"
    object_storage: str = "local-sha256"
    event_bus: str = "inprocess"
    orchestrator: str = "state-machine"
    speech_io: str = "none"
    telemetry: str = "json-stdout"
    webhook_dispatcher: str = "local-log"
    auth_provider: str = "api-key"
    rate_limiter: str = "in-memory"
    allow_paid_adapters: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AdapterSelection:
        source = os.environ if env is None else env

        def _get(name: str, default: str) -> str:
            val = source.get(name, "").strip()
            return val or default

        allow_paid = _get("EASINGAI_ALLOW_PAID_ADAPTERS", "false").lower() in {
            "1",
            "true",
            "yes",
        }
        return cls(
            model_gateway=_get("EASINGAI_MODEL_ADAPTER", "none"),
            data_connector=_get("EASINGAI_DATA_ADAPTER", "demo-empty"),
            oltp_storage=_get("EASINGAI_OLTP_ADAPTER", "sqlite"),
            olap_analytics=_get("EASINGAI_OLAP_ADAPTER", "duckdb"),
            vector_index=_get("EASINGAI_VECTOR_ADAPTER", "none"),
            object_storage=_get("EASINGAI_OBJECT_ADAPTER", "local-sha256"),
            event_bus=_get("EASINGAI_EVENT_BUS_ADAPTER", "inprocess"),
            orchestrator=_get("EASINGAI_ORCHESTRATOR_ADAPTER", "state-machine"),
            speech_io=_get("EASINGAI_SPEECH_ADAPTER", "none"),
            telemetry=_get("EASINGAI_TELEMETRY_ADAPTER", "json-stdout"),
            webhook_dispatcher=_get("EASINGAI_WEBHOOK_ADAPTER", "local-log"),
            auth_provider=_get("EASINGAI_AUTH_ADAPTER", "api-key"),
            rate_limiter=_get("EASINGAI_RATE_LIMIT_ADAPTER", "in-memory"),
            allow_paid_adapters=allow_paid,
        )


class PlatformContainer:
    """Typed registry hub passed into FastAPI routers and product modules."""

    def __init__(self, selection: AdapterSelection | None = None) -> None:
        self.selection = selection or AdapterSelection.from_env()
        self.models = AdapterRegistry[ModelGatewayPort](AdapterCapability.MODEL_GATEWAY)
        self.data_connectors = AdapterRegistry[DataConnectorPort](AdapterCapability.DATA_CONNECTOR)
        self.oltp = AdapterRegistry[OltpRepositoryPort](AdapterCapability.OLTP_STORAGE)
        self.olap = AdapterRegistry[OlapAnalyticsPort](AdapterCapability.OLAP_ANALYTICS)
        self.vectors = AdapterRegistry[VectorIndexPort](AdapterCapability.VECTOR_INDEX)
        self.objects = AdapterRegistry[ObjectStoragePort](AdapterCapability.OBJECT_STORAGE)
        self.events = AdapterRegistry[EventBusPort](AdapterCapability.EVENT_BUS)
        self.orchestrators = AdapterRegistry[OrchestratorPort](AdapterCapability.ORCHESTRATOR)
        self.speech = AdapterRegistry[SpeechIOPort](AdapterCapability.SPEECH_IO)
        self.telemetry = AdapterRegistry[TelemetryPort](AdapterCapability.TELEMETRY)
        self.detectors = AdapterRegistry[ModalityDetectorPort](AdapterCapability.MODALITY_DETECTOR)
        self.webhooks = AdapterRegistry[WebhookDispatcherPort](AdapterCapability.WEBHOOK_DISPATCHER)
        self.mcp_servers = AdapterRegistry[McpServerPort](AdapterCapability.MCP_SERVER)
        self.mcp_clients = AdapterRegistry[McpClientPort](AdapterCapability.MCP_CLIENT)
        self.auth = AdapterRegistry[AuthProviderPort](AdapterCapability.AUTH_PROVIDER)
        self.rate_limiters = AdapterRegistry[RateLimiterPort](AdapterCapability.RATE_LIMITER)

    def all_descriptors(self) -> list[AdapterDescriptor]:
        registries = (
            self.models,
            self.data_connectors,
            self.oltp,
            self.olap,
            self.vectors,
            self.objects,
            self.events,
            self.orchestrators,
            self.speech,
            self.telemetry,
            self.detectors,
            self.webhooks,
            self.mcp_servers,
            self.mcp_clients,
            self.auth,
            self.rate_limiters,
        )
        items: list[AdapterDescriptor] = []
        for registry in registries:
            items.extend(registry.list_descriptors())
        return items
