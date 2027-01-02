"""Unit tests for free/hybrid/priced provider switching, GraphRAG, and tiered ingestion contracts."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime
from typing import Any

import pytest

from easingai_core import (
    AdapterCapability,
    AdapterDescriptor,
    AdapterNotFound,
    AdapterRegistry,
    AdapterSelection,
    AdapterStatus,
    CostProfile,
    GraphEdge,
    GraphNode,
    HybridSearchHit,
    HybridSearchQuery,
    IngestTier,
    ParsedChunk,
    PlatformContainer,
    PresignedUploadRequest,
    PricingTier,
    StreamEvent,
    SwitchingMode,
)


class _TieredAdapter:
    def __init__(
        self,
        adapter_id: str,
        capability: AdapterCapability = AdapterCapability.MODEL_GATEWAY,
        *,
        tier: PricingTier,
        cost_usd: float = 0.0,
        status: AdapterStatus = AdapterStatus.AVAILABLE,
    ) -> None:
        self._descriptor = AdapterDescriptor(
            adapter_id=adapter_id,
            capability=capability,
            display_name=adapter_id,
            status=status,
            paid=tier is PricingTier.PAID or cost_usd > 0.0,
            estimated_cost_usd=cost_usd,
            pricing_tier=tier,
            cost_profile=CostProfile(
                pricing_tier=tier,
                estimated_cost_per_call_usd=cost_usd,
                billing_unit="call",
                requires_api_key=tier in {PricingTier.FREEMIUM, PricingTier.PAID},
            ),
        )

    @property
    def descriptor(self) -> AdapterDescriptor:
        return self._descriptor

    async def generate(
        self,
        *,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        actor: Any = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {"text": prompt}

    async def stream_generate(
        self,
        *,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        actor: Any = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[StreamEvent]:
        if False:  # pragma: no cover
            yield  # type: ignore[unreachable]


def test_strict_free_never_selects_paid_adapter() -> None:
    reg = AdapterRegistry[_TieredAdapter](AdapterCapability.MODEL_GATEWAY)
    reg.register(_TieredAdapter("claude-paid", tier=PricingTier.PAID, cost_usd=0.05))
    reg.register(_TieredAdapter("ollama-local", tier=PricingTier.SELF_HOSTED, cost_usd=0.0))

    chosen, decision = reg.resolve(switching_mode=SwitchingMode.STRICT_FREE, allow_paid=True)
    assert chosen.descriptor.adapter_id == "ollama-local"
    assert decision.pricing_tier is PricingTier.SELF_HOSTED
    assert decision.estimated_cost_usd == 0.0

    with pytest.raises(AdapterNotFound, match="strict_free"):
        reg.resolve(
            "claude-paid",
            switching_mode=SwitchingMode.STRICT_FREE,
            allow_paid=True,
            allow_downgrade_from_preferred=False,
        )

    # With downgrade allowed, explicit paid preference safely falls back to local free
    fallback, fb_decision = reg.resolve(
        "claude-paid",
        switching_mode=SwitchingMode.STRICT_FREE,
        allow_paid=True,
        allow_downgrade_from_preferred=True,
    )
    assert fallback.descriptor.adapter_id == "ollama-local"
    assert fb_decision.switched_from == "claude-paid"


def test_hybrid_mode_prefers_free_and_shifts_to_paid_only_within_caps() -> None:
    reg = AdapterRegistry[_TieredAdapter](AdapterCapability.MODEL_GATEWAY)
    reg.register(
        _TieredAdapter(
            "ollama-local", tier=PricingTier.SELF_HOSTED, status=AdapterStatus.UNAVAILABLE
        )
    )
    reg.register(_TieredAdapter("openrouter-paid", tier=PricingTier.PAID, cost_usd=0.02))

    # No free adapter available -> shifts to paid ONLY when allowed AND within both caps
    chosen, decision = reg.resolve(
        switching_mode=SwitchingMode.FREE_FIRST_WITH_CAP,
        allow_paid=True,
        max_call_cost_usd=0.05,
        remaining_daily_budget_usd=1.0,
    )
    assert chosen.descriptor.adapter_id == "openrouter-paid"
    assert "shifted to paid adapter within budget cap" in decision.reason

    # Exceeding per-call cap blocks paid shift
    with pytest.raises(AdapterNotFound):
        reg.resolve(
            switching_mode=SwitchingMode.FREE_FIRST_WITH_CAP,
            allow_paid=True,
            max_call_cost_usd=0.01,
            remaining_daily_budget_usd=1.0,
        )

    # Exceeding remaining daily budget blocks paid shift
    with pytest.raises(AdapterNotFound):
        reg.resolve(
            switching_mode=SwitchingMode.FREE_FIRST_WITH_CAP,
            allow_paid=True,
            max_call_cost_usd=0.05,
            remaining_daily_budget_usd=0.01,
        )


def test_priced_preferred_downgrades_gracefully_when_cap_exceeded() -> None:
    reg = AdapterRegistry[_TieredAdapter](AdapterCapability.MODEL_GATEWAY)
    reg.register(_TieredAdapter("claude-opus-paid", tier=PricingTier.PAID, cost_usd=0.25))
    reg.register(_TieredAdapter("openrouter-free", tier=PricingTier.FREE, cost_usd=0.0))

    # Within cap -> chooses paid
    chosen, decision = reg.resolve(
        switching_mode=SwitchingMode.PRICED_PREFERRED,
        allow_paid=True,
        max_call_cost_usd=0.50,
        remaining_daily_budget_usd=2.0,
    )
    assert chosen.descriptor.adapter_id == "claude-opus-paid"
    assert decision.pricing_tier is PricingTier.PAID

    # Cap exceeded -> downgrades cleanly to free and marks budget_capped=True
    downgraded, dg_decision = reg.resolve(
        switching_mode=SwitchingMode.PRICED_PREFERRED,
        allow_paid=True,
        max_call_cost_usd=0.10,
        remaining_daily_budget_usd=2.0,
    )
    assert downgraded.descriptor.adapter_id == "openrouter-free"
    assert dg_decision.budget_capped is True


def test_provider_profiles_stay_fail_closed_without_explicit_paid_opt_in() -> None:
    free_sel = AdapterSelection.from_env({})
    assert free_sel.provider_profile == "free"
    assert free_sel.switching_mode is SwitchingMode.STRICT_FREE
    assert free_sel.allow_paid_adapters is False
    assert free_sel.max_daily_spend_usd == 0.0

    # Setting profile=priced WITHOUT EASINGAI_ALLOW_PAID_ADAPTERS=true stays capped at $0
    unapproved = AdapterSelection.from_env(
        {
            "EASINGAI_PROVIDER_PROFILE": "priced",
            "EASINGAI_MAX_DAILY_SPEND_USD": "5.0",
        }
    )
    assert unapproved.switching_mode is SwitchingMode.PRICED_PREFERRED
    assert unapproved.allow_paid_adapters is False
    assert unapproved.max_daily_spend_usd == 0.0
    assert unapproved.max_call_cost_usd == 0.0

    approved = AdapterSelection.from_env(
        {
            "EASINGAI_PROVIDER_PROFILE": "hybrid",
            "EASINGAI_ALLOW_PAID_ADAPTERS": "true",
            "EASINGAI_MAX_DAILY_SPEND_USD": "2.5",
            "EASINGAI_MAX_CALL_COST_USD": "0.05",
            "EASINGAI_GRAPH_ADAPTER": "neo4j",
        }
    )
    assert approved.switching_mode is SwitchingMode.FREE_FIRST_WITH_CAP
    assert approved.allow_paid_adapters is True
    assert approved.max_daily_spend_usd == 2.5
    assert approved.max_call_cost_usd == 0.05
    assert approved.graph_store == "neo4j"

    container = PlatformContainer(approved)
    container.models.register(_TieredAdapter("ollama-local", tier=PricingTier.SELF_HOSTED))
    container.models.register(_TieredAdapter("litellm-paid", tier=PricingTier.PAID, cost_usd=0.02))
    snapshot = container.pricing_policy_snapshot()
    assert snapshot["total_ports"] == 23
    assert snapshot["adapters_by_capability_and_tier"]["model_gateway"] == {
        "free_or_self_hosted": ["ollama-local"],
        "freemium": [],
        "paid": ["litellm-paid"],
    }


def test_graph_hybrid_rag_and_tiered_ingestion_models() -> None:
    now = datetime.now(UTC)
    node = GraphNode(
        node_id="domain:example.invalid",
        labels=["Domain", "EntityIOC"],
        properties={"defanged": True},
        valid_from=now,
    )
    edge = GraphEdge(
        edge_id="edge-1",
        relation="APPEARS_IN",
        source_id=node.node_id,
        target_id="case:case-1",
        evidence_ids=["ev-1"],
        weight=0.9,
        valid_from=now,
    )
    assert edge.valid_to is None
    query = HybridSearchQuery(query_text="example.invalid", seed_entity_ids=[node.node_id])
    hit = HybridSearchHit(
        item_id="chunk-1",
        source_kind="fused",
        score=0.81,
        evidence_ids=["ev-1"],
        provenance_path=[node.node_id, "case:case-1"],
    )
    assert query.use_graph is True
    assert hit.rerank_score is None

    chunk = ParsedChunk(
        chunk_id="chunk-1",
        content_sha256="b" * 64,
        text="Verify account now at example.invalid",
    )
    upload = PresignedUploadRequest(
        filename="reel.mp4",
        mime_type="video/mp4",
        byte_size=1024,
        expected_sha256="c" * 64,
        modality="video",
    )
    assert chunk.parent_chunk_id is None
    assert upload.modality == "video"
    assert IngestTier.TIER_1_CPU_FAST.value == "tier_1_cpu_fast"


@pytest.mark.parametrize("model_kind", ["node", "edge"])
@pytest.mark.parametrize(
    ("valid_from", "valid_to"),
    [
        (datetime(2026, 1, 2, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)),
        (datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)),
    ],
)
def test_graph_validity_windows_reject_inverted_or_empty_intervals(
    model_kind: str, valid_from: datetime, valid_to: datetime
) -> None:
    values = {"valid_from": valid_from, "valid_to": valid_to}
    with pytest.raises(ValueError, match="valid_to must be later than valid_from"):
        if model_kind == "node":
            GraphNode(node_id="domain:example.invalid", labels=["Domain"], **values)
        else:
            GraphEdge(
                edge_id="edge-invalid",
                relation="APPEARS_IN",
                source_id="domain:example.invalid",
                target_id="case:case-1",
                **values,
            )


def test_graph_validity_window_allows_open_ended_and_positive_intervals() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = datetime(2026, 1, 2, tzinfo=UTC)
    open_node = GraphNode(node_id="domain:open.invalid", labels=["Domain"], valid_from=start)
    closed_edge = GraphEdge(
        edge_id="edge-valid",
        relation="APPEARS_IN",
        source_id="domain:open.invalid",
        target_id="case:case-1",
        valid_from=start,
        valid_to=end,
    )
    assert open_node.valid_to is None
    assert closed_edge.valid_to == end
