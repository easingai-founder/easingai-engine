import asyncio

import pytest

from edif.budget import SpendLedger
from edif.config import Settings
from edif.models import (
    ProviderMetadata,
    ProviderOperation,
    ProviderSearchResult,
    SearchRequest,
)
from edif.providers.empty import EmptyDemoProvider
from edif.registry import ProviderNotFound, ProviderRegistry
from edif.service import SearchService


class SlowProvider:
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="slow",
            display_name="Slow provider",
            operations=[ProviderOperation.SEARCH],
            timeout_seconds=0.001,
        )

    async def search(self, request: SearchRequest) -> ProviderSearchResult:
        await asyncio.sleep(0.02)
        return ProviderSearchResult(provider_id="slow")


class FailingProvider:
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="failing",
            display_name="Failing provider",
            operations=[ProviderOperation.SEARCH],
        )

    async def search(self, request: SearchRequest) -> ProviderSearchResult:
        raise RuntimeError("upstream failure")


def test_registry_uses_registration_order_and_explicit_selection() -> None:
    registry = ProviderRegistry()
    registry.register(SlowProvider())
    registry.register(EmptyDemoProvider())
    assert registry.select().metadata.provider_id == "slow"
    assert registry.select("demo-empty").metadata.provider_id == "demo-empty"


def test_registry_rejects_unknown_provider() -> None:
    registry = ProviderRegistry()
    with pytest.raises(ProviderNotFound):
        registry.select("missing")


def test_provider_timeout_is_enforced() -> None:
    registry = ProviderRegistry()
    registry.register(SlowProvider())
    service = SearchService(registry, Settings(), SpendLedger())
    with pytest.raises(TimeoutError):
        asyncio.run(service.search(SearchRequest(query="timeout test")))


def test_provider_failures_are_not_silently_converted_to_empty_results() -> None:
    registry = ProviderRegistry()
    registry.register(FailingProvider())
    service = SearchService(registry, Settings(), SpendLedger())
    with pytest.raises(RuntimeError, match="upstream failure"):
        asyncio.run(service.search(SearchRequest(query="failure test")))
