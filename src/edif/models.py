"""Stable API contracts shared by provider adapters and Signal Radar."""
from __future__ import annotations
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

def utc_now() -> datetime:
    return datetime.now(UTC)

class OpportunityCategory(StrEnum):
    HACKATHON = "hackathon"
    STARTUP_PROGRAM = "startup_program"
    CREDITS = "credits"
    GRANT = "grant"
    COMPETITION = "competition"
    OTHER = "other"

class EvidenceStatus(StrEnum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    CONFLICTED = "conflicted"
    STALE = "stale"

class OpportunityLifecycleStatus(StrEnum):
    UNKNOWN = "unknown"
    OPEN = "open"
    CLOSING_SOON = "closing_soon"
    EXPIRED = "expired"


class SourceAuthorityTier(StrEnum):
    OFFICIAL = "official"
    VERIFIED_AGGREGATOR = "verified_aggregator"
    COMMUNITY = "community"
    UNKNOWN = "unknown"


class ProviderOperation(StrEnum):
    SEARCH = "search"
    FETCH = "fetch"

class ProviderMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)
    provider_id: str
    display_name: str
    operations: list[ProviderOperation]
    enabled: bool = True
    paid: bool = False
    estimated_cost_usd: float = Field(default=0.0, ge=0)
    quota_description: str = "Unknown; provider must remain disabled until verified."
    timeout_seconds: float = Field(default=10.0, gt=0)

class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    category: OpportunityCategory | None = None
    geography: str | None = Field(default=None, max_length=120)
    limit: int = Field(default=20, ge=1, le=100)
    provider_id: str | None = None

class Evidence(BaseModel):
    source_url: HttpUrl
    excerpt: str | None = Field(default=None, max_length=2000)
    retrieved_at: datetime = Field(default_factory=utc_now)
    last_verified_at: datetime | None = None

class Opportunity(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=2, max_length=300)
    organizer: str | None = Field(default=None, max_length=200)
    category: OpportunityCategory = OpportunityCategory.OTHER
    geography: str | None = Field(default=None, max_length=120)
    eligibility: str | None = Field(default=None, max_length=2000)
    benefits: list[str] = Field(default_factory=list)
    deadline: datetime | None = None
    evidence: list[Evidence] = Field(min_length=1)
    confidence: float = Field(default=0.5, ge=0, le=1)
    status: EvidenceStatus = EvidenceStatus.UNVERIFIED
    lifecycle_status: OpportunityLifecycleStatus = OpportunityLifecycleStatus.UNKNOWN
    source_trust_tier: SourceAuthorityTier = SourceAuthorityTier.UNKNOWN
    last_seen_at: datetime | None = None
    last_verified_at: datetime | None = None
    review_required: bool = True
    review_reasons: list[str] = Field(default_factory=list)
    relevance_score: float | None = Field(default=None, ge=0, le=1)
    conflict_fields: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def canonical_key(self) -> str:
        source = urlparse(str(self.evidence[0].source_url))
        host = source.netloc.lower().removeprefix("www.")
        path = source.path.rstrip("/").lower()
        return f"{host}{path}|{self.title.casefold().strip()}"

class ProviderSearchResult(BaseModel):
    provider_id: str
    items: list[Opportunity] = Field(default_factory=list)
    retrieved_at: datetime = Field(default_factory=utc_now)
    latency_ms: float = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)

class SearchResponse(BaseModel):
    query: str
    provider_id: str
    items: list[Opportunity]
    retrieved_at: datetime = Field(default_factory=utc_now)
    latency_ms: float = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)

class NormalizeRequest(BaseModel):
    items: list[Opportunity] = Field(default_factory=list, max_length=500)
    freshness_days: int = Field(default=30, ge=1, le=365)

class NormalizeResponse(BaseModel):
    total_received: int
    total_unique: int
    items: list[Opportunity]

class FetchRequest(BaseModel):
    urls: list[HttpUrl] = Field(min_length=1, max_length=10)


class FetchedPage(BaseModel):
    url: HttpUrl
    title: str | None = None
    text: str
    retrieved_at: datetime = Field(default_factory=utc_now)


class ProviderFetchResult(BaseModel):
    provider_id: str
    pages: list[FetchedPage] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    retrieved_at: datetime = Field(default_factory=utc_now)
    latency_ms: float = Field(default=0, ge=0)


class FetchResponse(BaseModel):
    provider_id: str
    pages: list[FetchedPage]
    errors: list[str] = Field(default_factory=list)
    retrieved_at: datetime = Field(default_factory=utc_now)
    latency_ms: float = Field(default=0, ge=0)
