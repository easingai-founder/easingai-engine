"""Provider adapter protocol."""
from __future__ import annotations
from typing import Protocol
from edif.models import ProviderMetadata, ProviderSearchResult, SearchRequest

class ProviderAdapter(Protocol):
    @property
    def metadata(self) -> ProviderMetadata: ...
    async def search(self, request: SearchRequest) -> ProviderSearchResult: ...
