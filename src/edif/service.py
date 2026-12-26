"""Application service coordinating registry, budget guard and providers."""
from __future__ import annotations
import asyncio
import time
from edif.budget import UsageLedger
from edif.config import Settings
from edif.models import SearchRequest, SearchResponse
from edif.registry import ProviderRegistry

class SearchService:
    def __init__(self, registry: ProviderRegistry, settings: Settings, ledger: UsageLedger) -> None:
        self.registry = registry
        self.settings = settings
        self.ledger = ledger

    async def search(
        self, request: SearchRequest, request_id: str | None = None
    ) -> SearchResponse:
        provider = self.registry.select(request.provider_id)
        metadata = provider.metadata
        # Reserve before network I/O; failed/interrupted calls remain conservatively accounted.
        self.ledger.reserve(metadata, self.settings, request_id=request_id)
        timeout = min(metadata.timeout_seconds, self.settings.request_timeout_seconds)
        started = time.perf_counter()
        result = await asyncio.wait_for(provider.search(request), timeout=timeout)
        elapsed_ms = (time.perf_counter() - started) * 1000
        return SearchResponse(
            query=request.query,
            provider_id=result.provider_id,
            items=result.items[: request.limit],
            retrieved_at=result.retrieved_at,
            latency_ms=max(result.latency_ms, elapsed_ms),
            warnings=result.warnings,
        )
