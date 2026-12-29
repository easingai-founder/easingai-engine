"""Unit tests for easingai_core hexagonal ports, registry, streaming, and webhooks."""

from __future__ import annotations

import pytest

from easingai_core import (
    SCHEMA_VERSION,
    ActorContext,
    AdapterCapability,
    AdapterDescriptor,
    AdapterNotFound,
    AdapterRegistry,
    AdapterSelection,
    AdapterStatus,
    McpToolCall,
    McpToolResult,
    McpToolSafetyTier,
    McpToolSpec,
    PlatformContainer,
    StreamEvent,
    StreamEventType,
    WebhookVerificationError,
    format_ndjson,
    format_sse,
    format_sse_comment,
    sign_webhook_payload,
    verify_webhook_signature,
)


class _FakeAdapter:
    def __init__(
        self,
        adapter_id: str,
        capability: AdapterCapability = AdapterCapability.MODEL_GATEWAY,
        *,
        status: AdapterStatus = AdapterStatus.AVAILABLE,
        paid: bool = False,
    ) -> None:
        self._descriptor = AdapterDescriptor(
            adapter_id=adapter_id,
            capability=capability,
            display_name=adapter_id,
            status=status,
            paid=paid,
            estimated_cost_usd=0.05 if paid else 0.0,
        )

    @property
    def descriptor(self) -> AdapterDescriptor:
        return self._descriptor


def test_registry_enforces_capability_duplicates_and_paid_guard() -> None:
    reg = AdapterRegistry[_FakeAdapter](AdapterCapability.MODEL_GATEWAY)
    free = _FakeAdapter("local-none")
    paid = _FakeAdapter("paid-llm", paid=True)
    down = _FakeAdapter("broken", status=AdapterStatus.UNAVAILABLE)

    reg.register(paid)
    reg.register(down)
    reg.register(free)

    with pytest.raises(ValueError, match="already registered"):
        reg.register(free)
    with pytest.raises(ValueError, match="capability"):
        reg.register(_FakeAdapter("wrong", AdapterCapability.OLTP_STORAGE))

    # Default selection skips paid & unavailable adapters
    assert reg.select().descriptor.adapter_id == "local-none"
    # Explicit paid selection fails closed unless allow_paid=True
    with pytest.raises(AdapterNotFound, match="paid"):
        reg.select("paid-llm")
    assert reg.select("paid-llm", allow_paid=True).descriptor.adapter_id == "paid-llm"
    with pytest.raises(AdapterNotFound, match="not available"):
        reg.select("broken")


def test_platform_container_defaults_to_zero_spend_local_adapters() -> None:
    selection = AdapterSelection.from_env({})
    assert selection.allow_paid_adapters is False
    assert selection.oltp_storage == "sqlite"
    assert selection.olap_analytics == "duckdb"
    assert selection.event_bus == "inprocess"
    assert selection.orchestrator == "state-machine"
    assert selection.model_gateway == "none"

    container = PlatformContainer(selection)
    assert container.all_descriptors() == []

    overridden = AdapterSelection.from_env(
        {
            "EASINGAI_MODEL_ADAPTER": "litellm",
            "EASINGAI_OLTP_ADAPTER": "postgres-supabase",
            "EASINGAI_OLAP_ADAPTER": "clickhouse",
            "EASINGAI_EVENT_BUS_ADAPTER": "gcp-pubsub",
            "EASINGAI_ORCHESTRATOR_ADAPTER": "langgraph",
            "EASINGAI_SPEECH_ADAPTER": "faster-whisper",
            "EASINGAI_ALLOW_PAID_ADAPTERS": "true",
        }
    )
    assert overridden.model_gateway == "litellm"
    assert overridden.oltp_storage == "postgres-supabase"
    assert overridden.olap_analytics == "clickhouse"
    assert overridden.event_bus == "gcp-pubsub"
    assert overridden.orchestrator == "langgraph"
    assert overridden.speech_io == "faster-whisper"
    assert overridden.allow_paid_adapters is True


def test_sse_and_ndjson_formatting() -> None:
    event = StreamEvent(
        event_id="evt-1",
        sequence=0,
        event_type=StreamEventType.DETECTOR_SIGNAL,
        case_id="case-1",
        source="text-url-cpu",
        payload={"score": 0.42},
    )
    assert event.schema_version == SCHEMA_VERSION
    sse = format_sse(event, retry_ms=1500)
    assert "retry: 1500\n" in sse
    assert "id: evt-1\n" in sse
    assert "event: detector_signal\n" in sse
    assert sse.endswith("\n\n")
    assert format_sse_comment("ping\nline") == ": ping line\n\n"

    ndjson = format_ndjson(event)
    assert ndjson.endswith("\n")
    assert '"event_id":"evt-1"' in ndjson


def test_webhook_hmac_signing_verification_and_replay_defense() -> None:
    payload = b'{"event_id":"evt-1","event_type":"case.completed"}'
    secret = "test-webhook-signing-value"
    sig, ts = sign_webhook_payload(payload=payload, secret=secret, timestamp=1_700_000_000)
    assert sig.startswith("sha256=")

    verify_webhook_signature(
        payload=payload,
        secret=secret,
        signature_header=sig,
        timestamp_header=ts,
        now=1_700_000_120,
    )

    with pytest.raises(WebhookVerificationError, match="mismatch"):
        verify_webhook_signature(
            payload=b'{"tampered":true}',
            secret=secret,
            signature_header=sig,
            timestamp_header=ts,
            now=1_700_000_120,
        )

    with pytest.raises(WebhookVerificationError, match="skew"):
        verify_webhook_signature(
            payload=payload,
            secret=secret,
            signature_header=sig,
            timestamp_header=ts,
            now=1_700_001_000,
        )


def test_mcp_and_actor_context_models() -> None:
    spec = McpToolSpec(
        name="trustlens_get_report",
        description="Retrieve cited report JSON for a case.",
        safety_tier=McpToolSafetyTier.READ_ONLY,
    )
    call = McpToolCall(
        tool_name=spec.name,
        arguments={"case_id": "case-1"},
        actor=ActorContext(tenant_id="tenant-a", actor_id="agent-1", roles=["reader"]),
    )
    result = McpToolResult(tool_name=call.tool_name, ok=True, content={"case_id": "case-1"})
    assert result.ok is True
    assert call.actor.tenant_id == "tenant-a"
