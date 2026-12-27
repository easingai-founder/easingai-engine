"""Conservative, deterministic verification of structured opportunity claims.

A claim is VERIFIED only when its normalized value appears in a source excerpt
that is still within the configured freshness window. This intentionally favors
false negatives over unsupported positive assertions; it does not establish
that a source is authoritative or that an excerpt is truthful.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field

from edif.models import Opportunity, OpportunityLifecycleStatus, SourceAuthorityTier
from edif.trust_policy import DEFAULT_TRUST_POLICY, TRUST_PRIORITY, TrustPolicy


class ClaimStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    STALE = "stale"
    CONFLICTED = "conflicted"


class SourceTrustTier(StrEnum):
    TRUSTED = "trusted"
    UNASSESSED = "unassessed"


class ClaimType(StrEnum):
    DEADLINE = "deadline"
    ELIGIBILITY = "eligibility"
    BENEFIT = "benefit"


class ClaimResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    claim_type: ClaimType
    claim: str
    status: ClaimStatus
    supporting_source_urls: list[str] = Field(default_factory=list)
    source_trust_tier: SourceTrustTier = SourceTrustTier.UNASSESSED
    human_review_required: bool = True
    reason: str


class OpportunityVerification(BaseModel):
    model_config = ConfigDict(frozen=True)
    opportunity_key: str
    status: ClaimStatus
    claims: list[ClaimResult]
    verified_claim_count: int
    unverified_claim_count: int
    stale_claim_count: int
    conflicted_claim_count: int
    human_review_required: bool
    checked_at: datetime
    source_trust_tier: SourceAuthorityTier = SourceAuthorityTier.UNKNOWN
    last_seen_at: datetime | None = None
    last_verified_at: datetime | None = None


class RankingExplanation(BaseModel):
    """Auditable factors used to order an analyzed opportunity."""

    model_config = ConfigDict(frozen=True)
    opportunity_key: str
    lifecycle_status: OpportunityLifecycleStatus
    lifecycle_priority: int = Field(ge=0, le=3)
    verification_status: ClaimStatus
    verification_priority: int = Field(ge=0, le=3)
    source_trust_tier: SourceAuthorityTier = SourceAuthorityTier.UNKNOWN
    trust_priority: int = Field(default=3, ge=0, le=3)
    confidence: float = Field(ge=0, le=1)
    review_required: bool = True
    review_reasons: list[str] = Field(default_factory=list)
    factor_scores: dict[str, float] = Field(default_factory=dict)
    rationale: str


def _normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _contains_normalized_phrase(phrase: str, excerpt: str) -> bool:
    """Match complete normalized tokens, not arbitrary substrings."""
    return bool(phrase) and f" {phrase} " in f" {excerpt} "


def _claim_values(opportunity: Opportunity) -> list[tuple[ClaimType, str]]:
    values: list[tuple[ClaimType, str]] = []
    if opportunity.deadline is not None:
        deadline = opportunity.deadline
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        values.append((ClaimType.DEADLINE, deadline.date().isoformat()))
    if opportunity.eligibility:
        values.append((ClaimType.ELIGIBILITY, opportunity.eligibility))
    values.extend((ClaimType.BENEFIT, benefit) for benefit in opportunity.benefits if benefit.strip())
    return values


def verify_opportunity_claims(
    opportunity: Opportunity,
    *,
    now: datetime | None = None,
    freshness_days: int = 30,
    trusted_source_domains: set[str] | None = None,
    trust_policy: TrustPolicy = DEFAULT_TRUST_POLICY,
) -> OpportunityVerification:
    """Verify each populated deadline/eligibility/benefit against fresh excerpts.

    Exact normalized phrase matching is deliberately conservative. Deadline
    claims are checked against both ISO date and common YYYY-MM-DD text forms.
    Conflicting claims already identified by Signal Radar remain conflicted.
    """
    if freshness_days < 0:
        raise ValueError("freshness_days must be greater than or equal to zero")

    checked_at = now or datetime.now(UTC)
    if checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=UTC)
    stale_before = checked_at - timedelta(days=freshness_days)
    trusted_domains = {
        domain.casefold().strip(".")
        for domain in (trusted_source_domains or set())
        if domain.strip(".")
    }
    results: list[ClaimResult] = []

    for claim_type, claim in _claim_values(opportunity):
        normalized_claim = _normalize(claim)
        matching_urls: list[str] = []
        matching_dates = {normalized_claim}
        if claim_type is ClaimType.DEADLINE:
            matching_dates.add(_normalize(claim.replace("-", " ")))
        stale_match = False
        future_match = False

        for evidence in opportunity.evidence:
            excerpt = _normalize(evidence.excerpt or "")
            if not excerpt or not any(
                _contains_normalized_phrase(candidate, excerpt)
                for candidate in matching_dates
            ):
                continue
            retrieved_at = evidence.retrieved_at
            if retrieved_at.tzinfo is None:
                retrieved_at = retrieved_at.replace(tzinfo=UTC)
            if retrieved_at > checked_at:
                future_match = True
                continue
            if retrieved_at < stale_before:
                stale_match = True
                continue
            matching_urls.append(str(evidence.source_url))

        trusted_match = bool(matching_urls) and all(
            (host := (urlparse(url).hostname or "").casefold().rstrip("."))
            and any(host == domain or host.endswith(f".{domain}") for domain in trusted_domains)
            for url in matching_urls
        )
        claim_trust_tier = (
            SourceTrustTier.TRUSTED if trusted_match else SourceTrustTier.UNASSESSED
        )

        if matching_urls:
            status = ClaimStatus.VERIFIED
            reason = "Exact normalized claim phrase found in fresh source excerpt."
        elif future_match:
            status = ClaimStatus.UNVERIFIED
            reason = "Matching excerpt has a retrieval timestamp later than the verification time."
        elif stale_match:
            status = ClaimStatus.STALE
            reason = "Matching excerpt exists, but its retrieval timestamp is outside the freshness window."
        else:
            status = ClaimStatus.UNVERIFIED
            reason = "No fresh source excerpt contains the exact normalized claim phrase."

        results.append(ClaimResult(
            claim_type=claim_type,
            claim=claim,
            status=status,
            supporting_source_urls=sorted(set(matching_urls)),
            source_trust_tier=claim_trust_tier,
            human_review_required=(
                status is not ClaimStatus.VERIFIED
                or claim_trust_tier is not SourceTrustTier.TRUSTED
            ),
            reason=reason,
        ))

    if opportunity.conflict_fields:
        overall = ClaimStatus.CONFLICTED
        results = [
            result.model_copy(update={
                "status": ClaimStatus.CONFLICTED,
                "human_review_required": True,
                "reason": "Signal Radar identified conflicting values for this opportunity.",
            })
            for result in results
        ]
    elif not results:
        overall = ClaimStatus.UNVERIFIED
    elif any(result.status is ClaimStatus.STALE for result in results):
        overall = ClaimStatus.STALE
    elif any(result.status is ClaimStatus.UNVERIFIED for result in results):
        overall = ClaimStatus.UNVERIFIED
    else:
        overall = ClaimStatus.VERIFIED

    non_future_times = [
        ev.retrieved_at.replace(tzinfo=UTC) if ev.retrieved_at.tzinfo is None else ev.retrieved_at
        for ev in opportunity.evidence
    ]
    non_future_times = [ts for ts in non_future_times if ts <= checked_at]
    last_seen_at = max(non_future_times) if non_future_times else None
    last_verified_at = checked_at if overall is ClaimStatus.VERIFIED else None

    if overall is ClaimStatus.VERIFIED and results:
        # Each verified claim gets its best supporting authority tier; the opportunity
        # takes the weakest tier across claims so no verified claim rests on weaker backing.
        per_claim_best = [
            trust_policy.classify_evidence(
                opportunity.evidence,
                now=checked_at,
                supporting_urls=claim.supporting_source_urls,
            )
            for claim in results
        ]
        source_authority_tier = max(per_claim_best, key=lambda tier: TRUST_PRIORITY[tier])
    else:
        source_authority_tier = trust_policy.classify_evidence(opportunity.evidence, now=checked_at)

    return OpportunityVerification(
        opportunity_key=opportunity.canonical_key,
        status=overall,
        claims=results,
        verified_claim_count=sum(c.status is ClaimStatus.VERIFIED for c in results),
        unverified_claim_count=sum(c.status is ClaimStatus.UNVERIFIED for c in results),
        stale_claim_count=sum(c.status is ClaimStatus.STALE for c in results),
        conflicted_claim_count=sum(c.status is ClaimStatus.CONFLICTED for c in results),
        human_review_required=not results or any(c.human_review_required for c in results),
        checked_at=checked_at,
        source_trust_tier=source_authority_tier,
        last_seen_at=last_seen_at,
        last_verified_at=last_verified_at,
    )


class OpportunityAnalysisResponse(BaseModel):
    """Normalized opportunities paired with claim verification and ranking details."""

    model_config = ConfigDict(frozen=True)
    total_received: int
    total_unique: int
    items: list[Opportunity]
    verifications: list[OpportunityVerification]
    ranking_explanations: list[RankingExplanation]
