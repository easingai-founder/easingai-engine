"""Application service coordinating registry, budget guard and providers."""
from __future__ import annotations
import asyncio
import time
from edif.budget import UsageLedger
from edif.config import Settings
from edif.models import SearchRequest, SearchResponse
from edif.observability import MetricsRegistry
from edif.registry import ProviderRegistry
from edif.resilience import CircuitBreakerRegistry, CircuitOpenError


class SearchService:
    def __init__(
        self,
        registry: ProviderRegistry,
        settings: Settings,
        ledger: UsageLedger,
        metrics: MetricsRegistry | None = None,
        circuit_breakers: CircuitBreakerRegistry | None = None,
    ) -> None:
        self.registry = registry
        self.settings = settings
        self.ledger = ledger
        self.metrics = metrics
        self.circuit_breakers = circuit_breakers

    async def search(
        self, request: SearchRequest, request_id: str | None = None
    ) -> SearchResponse:
        provider = self.registry.select(request.provider_id)
        metadata = provider.metadata
        if (
            self.circuit_breakers is not None
            and not self.circuit_breakers.allow_request(metadata.provider_id)
        ):
            raise CircuitOpenError(
                f"Provider '{metadata.provider_id}' circuit breaker is open"
            )
        # Reserve before network I/O; failed/interrupted calls remain conservatively accounted.
        self.ledger.reserve(metadata, self.settings, request_id=request_id)
        timeout = min(metadata.timeout_seconds, self.settings.request_timeout_seconds)
        started = time.perf_counter()
        try:
            result = await asyncio.wait_for(provider.search(request), timeout=timeout)
        except TimeoutError:
            elapsed_ms = (time.perf_counter() - started) * 1000
            if self.circuit_breakers is not None:
                self.circuit_breakers.record_failure(metadata.provider_id)
            if self.metrics is not None:
                self.metrics.record_provider_call(
                    metadata.provider_id,
                    latency_ms=elapsed_ms,
                    cost_usd=metadata.estimated_cost_usd,
                    error=True,
                    timeout=True,
                )
            raise
        except Exception:
            elapsed_ms = (time.perf_counter() - started) * 1000
            if self.circuit_breakers is not None:
                self.circuit_breakers.record_failure(metadata.provider_id)
            if self.metrics is not None:
                self.metrics.record_provider_call(
                    metadata.provider_id,
                    latency_ms=elapsed_ms,
                    cost_usd=metadata.estimated_cost_usd,
                    error=True,
                )
            raise
        elapsed_ms = (time.perf_counter() - started) * 1000
        reported_latency = max(result.latency_ms, elapsed_ms)
        if self.circuit_breakers is not None:
            self.circuit_breakers.record_success(metadata.provider_id)
        if self.metrics is not None:
            self.metrics.record_provider_call(
                metadata.provider_id,
                latency_ms=reported_latency,
                cost_usd=metadata.estimated_cost_usd,
            )
        return SearchResponse(
            query=request.query,
            provider_id=result.provider_id,
            items=result.items[: request.limit],
            retrieved_at=result.retrieved_at,
            latency_ms=reported_latency,
            warnings=result.warnings,
        )
