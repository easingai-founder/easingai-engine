import asyncio

import httpx

from edif.models import OpportunityCategory, SearchRequest
from edif.providers.tinyfish import TinyFishSearchProvider


def test_tinyfish_search_maps_structured_results_without_verifying_them() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-API-Key"] == "test-secret"
        assert request.url.params["query"] == "AI startup credits"
        assert request.url.params["location"] == "IN"
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Startup Credits",
                        "site_name": "Example Foundation",
                        "snippet": "Programme details and application information.",
                        "url": "example.org/programme",
                    }
                ]
            },
        )

    async def run_search():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        provider = TinyFishSearchProvider(api_key="test-secret", client=client)
        try:
            return await provider.search(
                SearchRequest(
                    query="AI startup credits",
                    category=OpportunityCategory.CREDITS,
                )
            )
        finally:
            await client.aclose()

    result = asyncio.run(run_search())
    assert result.provider_id == "tinyfish-search"
    assert len(result.items) == 1
    assert str(result.items[0].evidence[0].source_url) == "https://example.org/programme"
    assert result.items[0].status == "unverified"
    assert result.items[0].confidence == 0.45
    assert result.items[0].organizer is None


def test_tinyfish_skips_malformed_results() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [{"title": "Missing URL"}, "bad"]})

    async def run_search():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        provider = TinyFishSearchProvider(api_key="test-secret", client=client)
        try:
            return await provider.search(SearchRequest(query="startup programme"))
        finally:
            await client.aclose()

    result = asyncio.run(run_search())
    assert result.items == []
    assert len(result.warnings) == 2

def test_tinyfish_fetch_returns_clean_page_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.host == "api.fetch.tinyfish.ai"
        assert request.headers["X-API-Key"] == "test-secret"
        assert request.read() == b'{"urls":["https://example.org/source"],"format":"markdown"}'
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "url": "https://example.org/source",
                        "title": "Programme details",
                        "text": "# Programme\n\nApplications are open.",
                    }
                ],
                "errors": [],
            },
        )

    async def run_fetch():
        from edif.models import FetchRequest

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        provider = TinyFishSearchProvider(api_key="test-secret", client=client)
        try:
            return await provider.fetch(
                FetchRequest(urls=["https://example.org/source"])
            )
        finally:
            await client.aclose()

    result = asyncio.run(run_fetch())
    assert len(result.pages) == 1
    assert result.pages[0].title == "Programme details"
    assert "Applications are open" in result.pages[0].text
