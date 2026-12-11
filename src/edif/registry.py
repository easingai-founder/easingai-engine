"""Provider registry and deterministic provider selection."""
from __future__ import annotations
from edif.models import ProviderMetadata, ProviderOperation
from edif.providers.base import ProviderAdapter

class ProviderNotFound(LookupError):
    pass

class ProviderRegistry:
    def __init__(self) -> None:
        self._providers: dict[str, ProviderAdapter] = {}

    def register(self, provider: ProviderAdapter) -> None:
        provider_id = provider.metadata.provider_id
        if provider_id in self._providers:
            raise ValueError(f"Provider already registered: {provider_id}")
        self._providers[provider_id] = provider

    def get(self, provider_id: str) -> ProviderAdapter:
        try:
            return self._providers[provider_id]
        except KeyError as exc:
            raise ProviderNotFound(provider_id) from exc

    def select(self, provider_id: str | None = None) -> ProviderAdapter:
        if provider_id:
            provider = self.get(provider_id)
            if ProviderOperation.SEARCH not in provider.metadata.operations:
                raise ProviderNotFound(f"Provider does not support search: {provider_id}")
            return provider
        candidates = sorted(self._providers.values(), key=lambda item: item.metadata.provider_id)
        for provider in candidates:
            metadata: ProviderMetadata = provider.metadata
            if metadata.enabled and ProviderOperation.SEARCH in metadata.operations:
                return provider
        raise ProviderNotFound("No enabled provider supports search")

    def list_metadata(self) -> list[ProviderMetadata]:
        return [self._providers[key].metadata for key in sorted(self._providers)]
