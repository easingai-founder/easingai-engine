"""No-network demo provider. It proves the API contract without fabricating data."""
from edif.models import ProviderMetadata, ProviderOperation, ProviderSearchResult, SearchRequest

class EmptyDemoProvider:
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="demo-empty",
            display_name="Empty Demo Provider",
            operations=[ProviderOperation.SEARCH],
            enabled=True,
            paid=False,
            estimated_cost_usd=0.0,
            quota_description="Local adapter; performs no network requests.",
        )

    async def search(self, request: SearchRequest) -> ProviderSearchResult:
        return ProviderSearchResult(
            provider_id=self.metadata.provider_id,
            items=[],
            warnings=["No external provider is configured. Empty results are intentional; no opportunity data has been fabricated."],
        )
