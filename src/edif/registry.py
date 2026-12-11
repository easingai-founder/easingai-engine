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

    def select(\n        self,\n        provider_id: str | None = None,\n        operation: ProviderOperation = ProviderOperation.SEARCH,\n    ) -> ProviderAdapter:
        if provider_id:
            provider = self.get(provider_id)
            if operation not in provider.metadata.operations:
                raise ProviderNotFound(f"Provider does not support {operation.value}: {provider_id}")
            return provider
        for provider in self._providers.values():
            metadata: ProviderMetadata = provider.metadata
            if metadata.enabled and operation in metadata.operations:
                return provider
        raise ProviderNotFound(f"No enabled provider supports {operation.value}")

    def list_metadata(self) -> list[ProviderMetadata]:
        return [self._providers[key].metadata for key in sorted(self._providers)]
