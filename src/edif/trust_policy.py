"""Deterministic source trust-tier classification and human-review routing policy."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field

from edif.models import (
    Evidence,
    Opportunity,
    OpportunityCategory,
    OpportunityLifecycleStatus,
    SourceAuthorityTier,
)

DEFAULT_OFFICIAL_SUFFIXES: tuple[str, ...] = (
    ".gov",
    ".gov.in",
    ".nic.in",
    ".gov.uk",
    ".europa.eu",
    ".edu",
    ".ac.in",
    ".ac.uk",
)

TRUST_PRIORITY: dict[SourceAuthorityTier, int] = {
    SourceAuthorityTier.OFFICIAL: 0,
    SourceAuthorityTier.VERIFIED_AGGREGATOR: 1,
    SourceAuthorityTier.COMMUNITY: 2,
    SourceAuthorityTier.UNKNOWN: 3,
}

HIGH_IMPACT_CATEGORIES: frozenset[OpportunityCategory] = frozenset(
    {
        OpportunityCategory.GRANT,
        OpportunityCategory.CREDITS,
        OpportunityCategory.STARTUP_PROGRAM,
    }
)


def _normalize_host(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    return host.removeprefix("www.")


def _matches_domain(host: str, domains: frozenset[str]) -> bool:
    return any(host == domain or host.endswith(f".{domain}") for domain in domains)


@dataclass(frozen=True, slots=True)
class TrustPolicy:
    """Configurable host rules for source authority classification.

    Unknown domains deliberately fail closed to UNKNOWN rather than being
    treated as authoritative.
    """

    official_domains: frozenset[str] = field(default_factory=frozenset)
    verified_aggregator_domains: frozenset[str] = field(default_factory=frozenset)
    community_domains: frozenset[str] = field(default_factory=frozenset)
    official_suffixes: tuple[str, ...] = DEFAULT_OFFICIAL_SUFFIXES
    min_confidence_without_review: float = 0.7

    def __post_init__(self) -> None:
        if not 0.0 <= self.min_confidence_without_review <= 1.0:
            raise ValueError("min_confidence_without_review must be between 0.0 and 1.0")

    def classify_url(self, url: str) -> SourceAuthorityTier:
        """Classify a single source URL deterministically by hostname."""
        host = _normalize_host(url)
        if not host:
            return SourceAuthorityTier.UNKNOWN
        if _matches_domain(host, self.community_domains):
            return SourceAuthorityTier.COMMUNITY
        if _matches_domain(host, self.verified_aggregator_domains):
            return SourceAuthorityTier.VERIFIED_AGGREGATOR
        if _matches_domain(host, self.official_domains) or any(
            host.endswith(suffix) for suffix in self.official_suffixes
        ):
            return SourceAuthorityTier.OFFICIAL
        return SourceAuthorityTier.UNKNOWN

    def classify_evidence(
        self,
        evidence: list[Evidence],
        *,
        now: datetime | None = None,
        supporting_urls: list[str] | None = None,
    ) -> SourceAuthorityTier:
        """Classify the effective authority tier for an opportunity's evidence.

        Future-dated evidence is ignored so unverified timestamps cannot elevate
        trust. When supporting_urls are supplied, only those URLs are scored.
        """
        checked_at = now or datetime.now(UTC)
        if checked_at.tzinfo is None:
            checked_at = checked_at.replace(tzinfo=UTC)

        allowed_urls = set(supporting_urls) if supporting_urls is not None else None
        tiers: list[SourceAuthorityTier] = []
        for item in evidence:
            retrieved_at = (
                item.retrieved_at.replace(tzinfo=UTC)
                if item.retrieved_at.tzinfo is None
                else item.retrieved_at
            )
            if retrieved_at > checked_at:
                continue
            url = str(item.source_url)
            if allowed_urls is not None and url not in allowed_urls:
                continue
            tiers.append(self.classify_url(url))

        if not tiers:
            return SourceAuthorityTier.UNKNOWN
        return min(tiers, key=lambda tier: TRUST_PRIORITY[tier])


DEFAULT_TRUST_POLICY = TrustPolicy()


class ReviewRoutingDecision(BaseModel):
    """Auditable human-review routing decision for an analyzed opportunity."""

    model_config = ConfigDict(frozen=True)
    review_required: bool
    reasons: list[str] = Field(default_factory=list)
    source_trust_tier: SourceAuthorityTier = SourceAuthorityTier.UNKNOWN


def evaluate_review_policy(
    opportunity: Opportunity,
    *,
    verification_status: str,
    trust_tier: SourceAuthorityTier,
    lifecycle_status: OpportunityLifecycleStatus,
    claim_human_review_required: bool = False,
    policy: TrustPolicy = DEFAULT_TRUST_POLICY,
) -> ReviewRoutingDecision:
    """Require human review whenever evidence, trust, lifecycle or risk is uncertain."""
    reasons: list[str] = []

    if opportunity.conflict_fields:
        joined = ", ".join(sorted(opportunity.conflict_fields))
        reasons.append(f"conflicted_fields:{joined}")
    elif verification_status == "conflicted":
        reasons.append("conflicted_evidence")
    elif verification_status == "stale":
        reasons.append("stale_evidence")
    elif verification_status != "verified":
        reasons.append("unverified_claims")

    if claim_human_review_required:
        reasons.append("unassessed_supporting_source")

    if lifecycle_status is OpportunityLifecycleStatus.EXPIRED:
        reasons.append("opportunity_expired")
    elif lifecycle_status is OpportunityLifecycleStatus.UNKNOWN:
        reasons.append("deadline_unknown")

    if trust_tier in {SourceAuthorityTier.UNKNOWN, SourceAuthorityTier.COMMUNITY}:
        reasons.append(f"low_trust_source:{trust_tier.value}")

    if opportunity.confidence < policy.min_confidence_without_review:
        reasons.append(
            f"low_confidence:{opportunity.confidence:.3f}<{policy.min_confidence_without_review:.3f}"
        )

    if (
        opportunity.category in HIGH_IMPACT_CATEGORIES
        and trust_tier is not SourceAuthorityTier.OFFICIAL
    ):
        reasons.append(f"high_impact_non_official:{opportunity.category.value}")

    return ReviewRoutingDecision(
        review_required=bool(reasons),
        reasons=reasons,
        source_trust_tier=trust_tier,
    )
