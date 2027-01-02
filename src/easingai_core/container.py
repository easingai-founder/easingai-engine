"""Environment-driven composition root selecting adapters and cost-tier policies."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from easingai_core.ports import (
    AgentMemoryPort,
    AuthProviderPort,
    DataConnectorPort,
    DocumentParserPort,
    EmbeddingPort,
    EventBusPort,
    GraphStorePort,
    IngestPipelinePort,
    McpClientPort,
    McpServerPort,
    ModalityDetectorPort,
    ModelGatewayPort,
    ObjectStoragePort,
    OlapAnalyticsPort,
    OltpRepositoryPort,
    OrchestratorPort,
    RateLimiterPort,
    RerankerPort,
    SpeechIOPort,
    TelemetryPort,
    ThreatIntelExportPort,
    VectorIndexPort,
    WebhookDispatcherPort,
)
from easingai_core.registry import AdapterRegistry
from easingai_core.types import AdapterCapability, AdapterDescriptor, SwitchingMode

_PROFILE_MODE_MAP: dict[str, SwitchingMode] = {
    "free": SwitchingMode.STRICT_FREE,
    "hybrid": SwitchingMode.FREE_FIRST_WITH_CAP,
    "priced": SwitchingMode.PRICED_PREFERRED,
}


class AdapterSelection(BaseModel):
    """Env-driven provider selection; defaults strictly to zero-cost local adapters."""

    model_config = ConfigDict(frozen=True)
    provider_profile: str = "free"
    switching_mode: SwitchingMode = SwitchingMode.STRICT_FREE
    max_daily_spend_usd: float = Field(default=0.0, ge=0.0)
    max_call_cost_usd: float | None = Field(default=0.0, ge=0.0)
    allow_paid_adapters: bool = False

    model_gateway: str = "none"
    data_connector: str = "demo-empty"
    oltp_storage: str = "sqlite"
    olap_analytics: str = "duckdb"
    vector_index: str = "none"
    graph_store: str = "sqlite-graph"
    embedding: str = "none"
    reranker: str = "rrf-only"
    document_parser: str = "native"
    agent_memory: str = "in-memory"
    ingest_pipeline: str = "local-tiered"
    threat_intel_export: str = "stix-json"
    object_storage: str = "local-sha256"
    event_bus: str = "inprocess"
    orchestrator: str = "state-machine"
    speech_io: str = "none"
    telemetry: str = "json-stdout"
    webhook_dispatcher: str = "local-log"
    auth_provider: str = "api-key"
    rate_limiter: str = "in-memory"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> AdapterSelection:
        source = os.environ if env is None else env

        def _get(name: str, default: str) -> str:
            val = source.get(name, "").strip()
            return val or default

        def _get_float(name: str, default: float) -> float:
            raw = source.get(name, "").strip()
            if not raw:
                return default
            value = float(raw)
            if value < 0.0:
                raise ValueError(f"{name} must be non-negative")
            return value

        profile = _get("EASINGAI_PROVIDER_PROFILE", "free").lower()
        if profile not in _PROFILE_MODE_MAP:
            raise ValueError(
                f"Invalid EASINGAI_PROVIDER_PROFILE='{profile}'; expected one of: free, hybrid, priced"
            )
        default_mode = _PROFILE_MODE_MAP[profile]
        raw_mode = source.get("EASINGAI_SWITCHING_MODE", "").strip().lower()
        mode = SwitchingMode(raw_mode) if raw_mode else default_mode

        allow_paid = _get("EASINGAI_ALLOW_PAID_ADAPTERS", "false").lower() in {
            "1",
            "true",
            "yes",
        }
        max_daily = _get_float("EASINGAI_MAX_DAILY_SPEND_USD", 0.0)
        raw_max_call = source.get("EASINGAI_MAX_CALL_COST_USD", "").strip()
        max_call: float | None = (
            _get_float("EASINGAI_MAX_CALL_COST_USD", 0.0)
            if raw_max_call
            else (0.0 if not allow_paid else None)
        )

        # Profile remains fail-closed unless paid adapters are explicitly opted in.
        if not allow_paid:
            max_daily = 0.0
            max_call = 0.0

        return cls(
            provider_profile=profile,
            switching_mode=mode,
            max_daily_spend_usd=max_daily,
            max_call_cost_usd=max_call,
            allow_paid_adapters=allow_paid,
            model_gateway=_get("EASINGAI_MODEL_ADAPTER", "none"),
            data_connector=_get("EASINGAI_DATA_ADAPTER", "demo-empty"),
            oltp_storage=_get("EASINGAI_OLTP_ADAPTER", "sqlite"),
            olap_analytics=_get("EASINGAI_OLAP_ADAPTER", "duckdb"),
            vector_index=_get("EASINGAI_VECTOR_ADAPTER", "none"),
            graph_store=_get("EASINGAI_GRAPH_ADAPTER", "sqlite-graph"),
            embedding=_get("EASINGAI_EMBEDDING_ADAPTER", "none"),
            reranker=_get("EASINGAI_RERANKER_ADAPTER", "rrf-only"),
            document_parser=_get("EASINGAI_PARSER_ADAPTER", "native"),
            agent_memory=_get("EASINGAI_MEMORY_ADAPTER", "in-memory"),
            ingest_pipeline=_get("EASINGAI_INGEST_ADAPTER", "local-tiered"),
            threat_intel_export=_get("EASINGAI_INTEL_EXPORT_ADAPTER", "stix-json"),
            object_storage=_get("EASINGAI_OBJECT_ADAPTER", "local-sha256"),
            event_bus=_get("EASINGAI_EVENT_BUS_ADAPTER", "inprocess"),
            orchestrator=_get("EASINGAI_ORCHESTRATOR_ADAPTER", "state-machine"),
            speech_io=_get("EASINGAI_SPEECH_ADAPTER", "none"),
            telemetry=_get("EASINGAI_TELEMETRY_ADAPTER", "json-stdout"),
            webhook_dispatcher=_get("EASINGAI_WEBHOOK_ADAPTER", "local-log"),
            auth_provider=_get("EASINGAI_AUTH_ADAPTER", "api-key"),
            rate_limiter=_get("EASINGAI_RATE_LIMIT_ADAPTER", "in-memory"),
        )


class PlatformContainer:
    """Typed registry hub covering all 23 vendor-agnostic platform ports."""

    def __init__(self, selection: AdapterSelection | None = None) -> None:
        self.selection = selection or AdapterSelection.from_env()
        self.models = AdapterRegistry[ModelGatewayPort](AdapterCapability.MODEL_GATEWAY)
        self.data_connectors = AdapterRegistry[DataConnectorPort](AdapterCapability.DATA_CONNECTOR)
        self.oltp = AdapterRegistry[OltpRepositoryPort](AdapterCapability.OLTP_STORAGE)
        self.olap = AdapterRegistry[OlapAnalyticsPort](AdapterCapability.OLAP_ANALYTICS)
        self.vectors = AdapterRegistry[VectorIndexPort](AdapterCapability.VECTOR_INDEX)
        self.graphs = AdapterRegistry[GraphStorePort](AdapterCapability.GRAPH_STORE)
        self.embeddings = AdapterRegistry[EmbeddingPort](AdapterCapability.EMBEDDING)
        self.rerankers = AdapterRegistry[RerankerPort](AdapterCapability.RERANKER)
        self.parsers = AdapterRegistry[DocumentParserPort](AdapterCapability.DOCUMENT_PARSER)
        self.memories = AdapterRegistry[AgentMemoryPort](AdapterCapability.AGENT_MEMORY)
        self.ingest = AdapterRegistry[IngestPipelinePort](AdapterCapability.INGEST_PIPELINE)
        self.intel_exports = AdapterRegistry[ThreatIntelExportPort](
            AdapterCapability.THREAT_INTEL_EXPORT
        )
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

    def _all_registries(self) -> tuple[AdapterRegistry[Any], ...]:
        return (
            self.models,
            self.data_connectors,
            self.oltp,
            self.olap,
            self.vectors,
            self.graphs,
            self.embeddings,
            self.rerankers,
            self.parsers,
            self.memories,
            self.ingest,
            self.intel_exports,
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

    def all_descriptors(self) -> list[AdapterDescriptor]:
        items: list[AdapterDescriptor] = []
        for registry in self._all_registries():
            items.extend(registry.list_descriptors())
        return items

    def pricing_policy_snapshot(self) -> dict[str, Any]:
        """Return a safe read-only view of free-vs-priced switching policy and adapters."""
        descriptors = self.all_descriptors()
        by_capability: dict[str, dict[str, list[str]]] = {}
        for desc in descriptors:
            bucket = by_capability.setdefault(
                desc.capability.value,
                {"free_or_self_hosted": [], "freemium": [], "paid": []},
            )
            tier = desc.effective_pricing_tier.value
            if tier in {"free", "self_hosted"}:
                bucket["free_or_self_hosted"].append(desc.adapter_id)
            elif tier == "freemium":
                bucket["freemium"].append(desc.adapter_id)
            else:
                bucket["paid"].append(desc.adapter_id)

        return {
            "provider_profile": self.selection.provider_profile,
            "switching_mode": self.selection.switching_mode.value,
            "allow_paid_adapters": self.selection.allow_paid_adapters,
            "max_daily_spend_usd": self.selection.max_daily_spend_usd,
            "max_call_cost_usd": self.selection.max_call_cost_usd,
            "total_ports": len(self._all_registries()),
            "registered_adapters": len(descriptors),
            "adapters_by_capability_and_tier": by_capability,
        }
