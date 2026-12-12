"""TinyFish free Search and Fetch API adapter."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import HttpUrl, TypeAdapter

from edif.models import (
    Evidence,
    FetchRequest,
    FetchedPage,
    Opportunity,
    OpportunityCategory,
    ProviderFetchResult,
    ProviderMetadata,
    ProviderOperation,
    ProviderSearchResult,
    SearchRequest,
)


HTTP_URL_ADAPTER = TypeAdapter(HttpUrl)


class TinyFishSearchProvider:
    SEARCH_URL = "https://api.search.tinyfish.ai"
    FETCH_URL = "https://api.fetch.tinyfish.ai"

    def __init__(
        self,
        api_key: str,
        location: str = "IN",
        language: str = "en",
        timeout_seconds: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("TinyFish API key is required")
        self._api_key = api_key
        self._location = location
        self._language = language
        self._timeout_seconds = timeout_seconds
        self._client = client

    @classmethod
    def from_env(cls) -> TinyFishSearchProvider | None:
        enabled = os.getenv("EDIF_ENABLE_TINYFISH_SEARCH", "false").lower() in {
            "1", "true", "yes"
        }
        api_key = os.getenv("TINYFISH_API_KEY", "").strip()
        if not enabled or not api_key:
            return None
        return cls(
            api_key=api_key,
            location=os.getenv("EDIF_TINYFISH_LOCATION", "IN"),
            language=os.getenv("EDIF_TINYFISH_LANGUAGE", "en"),
        )

    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="tinyfish-search",
            display_name="TinyFish Search and Fetch",
            operations=[ProviderOperation.SEARCH, ProviderOperation.FETCH],
            enabled=True,
            paid=False,
            estimated_cost_usd=0.0,
            quota_description=(
                "Published free Search/Fetch allowances; verify current account limits "
                "and enforce provider rate limits."
            ),
            timeout_seconds=self._timeout_seconds,
        )

    async def search(self, request: SearchRequest) -> ProviderSearchResult:
        headers = {"X-API-Key": self._api_key}
        params = {
            "query": request.query,
            "location": self._location,
            "language": self._language,
        }
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self._timeout_seconds)
        try:
            response = await client.get(self.SEARCH_URL, params=params, headers=headers)
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
        finally:
            if owns_client:
                await client.aclose()

        items: list[Opportunity] = []
        warnings: list[str] = []
        raw_results = payload.get("results", [])
        if not isinstance(raw_results, list):
            raise ValueError("TinyFish Search returned an invalid results field")

        retrieved_at = datetime.now(UTC)
        for raw in raw_results[: request.limit]:
            if not isinstance(raw, dict):
                warnings.append("Skipped a malformed search result.")
                continue
            title = raw.get("title")
            raw_url = raw.get("url")
            if not isinstance(title, str) or not isinstance(raw_url, str):
                warnings.append("Skipped a result missing title or URL.")
                continue
            source_url = raw_url.strip()
            if not urlparse(source_url).scheme:
                source_url = f"https://{source_url.lstrip('/')}"
            parsed = urlparse(source_url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                warnings.append("Skipped a result with an invalid source URL.")
                continue
            snippet = raw.get("snippet")
            excerpt = snippet[:2000] if isinstance(snippet, str) else None
            site_name = raw.get("site_name")
            source_site_name = site_name if isinstance(site_name, str) else None
            items.append(
                Opportunity(
                    title=title[:300],
                    organizer=None,
                    category=request.category or OpportunityCategory.OTHER,
                    geography=request.geography,
                    evidence=[
                        Evidence(
                            source_url=HTTP_URL_ADAPTER.validate_python(source_url),
                            excerpt=excerpt,
                            retrieved_at=retrieved_at,
                        )
                    ],
                    confidence=0.45,
                    metadata={"source_site_name": source_site_name} if source_site_name else {},
                )
            )

        return ProviderSearchResult(
            provider_id=self.metadata.provider_id,
            items=items,
            retrieved_at=retrieved_at,
            warnings=warnings,
        )

    async def fetch(self, request: FetchRequest) -> ProviderFetchResult:
        headers = {"X-API-Key": self._api_key, "Content-Type": "application/json"}
        body = {"urls": [str(url) for url in request.urls], "format": "markdown"}
        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self._timeout_seconds)
        try:
            response = await client.post(self.FETCH_URL, json=body, headers=headers)
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
        finally:
            if owns_client:
                await client.aclose()

        raw_results = payload.get("results", [])
        raw_errors = payload.get("errors", [])
        if not isinstance(raw_results, list) or not isinstance(raw_errors, list):
            raise ValueError("TinyFish Fetch returned an invalid response shape")

        retrieved_at = datetime.now(UTC)
        pages: list[FetchedPage] = []
        errors = [str(error)[:500] for error in raw_errors[:20]]
        for raw in raw_results:
            if not isinstance(raw, dict):
                errors.append("Skipped malformed fetched page.")
                continue
            raw_url = raw.get("url")
            text = raw.get("text")
            if not isinstance(raw_url, str) or not isinstance(text, str):
                errors.append("Skipped fetched page missing URL or text.")
                continue
            title = raw.get("title")
            pages.append(
                FetchedPage(
                    url=HTTP_URL_ADAPTER.validate_python(raw_url),
                    title=title[:300] if isinstance(title, str) else None,
                    text=text[:100_000],
                    retrieved_at=retrieved_at,
                )
            )

        return ProviderFetchResult(
            provider_id=self.metadata.provider_id,
            pages=pages,
            errors=errors,
            retrieved_at=retrieved_at,
        )
