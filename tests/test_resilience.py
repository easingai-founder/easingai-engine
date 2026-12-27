import asyncio

import pytest
from fastapi.testclient import TestClient

from edif.api import app
from edif.budget import SpendLedger
from edif.config import Settings
from edif.models import (
    ProviderMetadata,
    ProviderOperation,
    ProviderSearchResult,
    SearchRequest,
)
from edif.registry import ProviderRegistry
from edif.resilience import CircuitBreakerRegistry, CircuitOpenError, CircuitState
from edif.service import SearchService


class FlakyProvider:
    def __init__(self, should_fail: bool = True) -> None:
        self.should_fail = should_fail

    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="flaky",
            display_name="Flaky provider",
            operations=[ProviderOperation.SEARCH],
        )

    async def search(self, request: SearchRequest) -> ProviderSearchResult:
        if self.should_fail:
            raise RuntimeError("boom")
        return ProviderSearchResult(provider_id="flaky")


def test_circuit_breaker_opens_half_opens_and_recovers() -> None:
    clock = [100.0]
    breakers = CircuitBreakerRegistry(
        failure_threshold=2,
        recovery_seconds=30.0,
        time_fn=lambda: clock[0],
    )

    assert breakers.allow_request("p1") is True
    assert breakers.record_failure("p1") is CircuitState.CLOSED
    assert breakers.record_failure("p1") is CircuitState.OPEN
    assert breakers.allow_request("p1") is False

    clock[0] += 29.0
    assert breakers.allow_request("p1") is False

    clock[0] += 2.0
    assert breakers.state_of("p1") is CircuitState.HALF_OPEN
    assert breakers.allow_request("p1") is True
    breakers.record_success("p1")
    assert breakers.state_of("p1") is CircuitState.CLOSED


def test_circuit_breaker_retrips_on_half_open_failure() -> None:
    clock = [0.0]
    breakers = CircuitBreakerRegistry(
        failure_threshold=1,
        recovery_seconds=10.0,
        time_fn=lambda: clock[0],
    )

    assert breakers.record_failure("p1") is CircuitState.OPEN
    clock[0] += 11.0
    assert breakers.allow_request("p1") is True
    assert breakers.record_failure("p1") is CircuitState.OPEN
    assert breakers.snapshot()["p1"]["total_trips"] == 2


def test_search_service_blocks_calls_when_circuit_open() -> None:
    provider = FlakyProvider(should_fail=True)
    registry = ProviderRegistry()
    registry.register(provider)
    breakers = CircuitBreakerRegistry(failure_threshold=1, recovery_seconds=60.0)
    service = SearchService(
        registry,
        Settings(),
        SpendLedger(),
        circuit_breakers=breakers,
    )

    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(service.search(SearchRequest(query="first")))

    with pytest.raises(CircuitOpenError, match="circuit breaker is open"):
        asyncio.run(service.search(SearchRequest(query="second")))


def test_settings_parses_domain_allowlists_and_validates_thresholds(monkeypatch) -> None:
    monkeypatch.setenv("EDIF_TRUSTED_SOURCE_DOMAINS", " www.StartupIndia.gov.in , .example.org. ")
    monkeypatch.setenv("EDIF_OFFICIAL_DOMAINS", "grants.example")
    monkeypatch.setenv("EDIF_CIRCUIT_BREAKER_FAILURE_THRESHOLD", "5")
    cfg = Settings.from_env()

    assert cfg.trusted_source_domains == frozenset({"startupindia.gov.in", "example.org"})
    assert cfg.official_domains == frozenset({"grants.example"})
    assert cfg.circuit_breaker_failure_threshold == 5

    monkeypatch.setenv("EDIF_CIRCUIT_BREAKER_FAILURE_THRESHOLD", "0")
    with pytest.raises(ValueError, match="at least 1"):
        Settings.from_env()


def test_policy_endpoint_and_circuit_open_http_503(monkeypatch) -> None:
    import edif.api as api

    with TestClient(app) as client:
        policy = client.get("/v1/policy")
        assert policy.status_code == 200
        body = policy.json()
        assert body["allow_paid_providers"] is False
        assert body["max_daily_spend_usd"] == 0.0
        assert "api_key" not in body

        breakers = CircuitBreakerRegistry(failure_threshold=1, recovery_seconds=60.0)
        breakers.record_failure("demo-empty")
        monkeypatch.setattr(api, "circuit_breakers", breakers)
        monkeypatch.setattr(api.search_service, "circuit_breakers", breakers)

        blocked = client.post("/v1/search", json={"query": "blocked by breaker"})
        assert blocked.status_code == 503
        assert blocked.json()["code"] == "provider_circuit_open"
