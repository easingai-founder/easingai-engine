"""Deterministic normalization, deduplication and conflict detection."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from edif.evidence_verification import (
    ClaimStatus,
    OpportunityAnalysisResponse,
    RankingExplanation,
    verify_opportunity_claims,
)
from edif.models import (
    EvidenceStatus,
    NormalizeResponse,
    Opportunity,
    OpportunityLifecycleStatus,
    utc_now,
)


def classify_lifecycle(
    deadline: datetime | None,
    *,
    now: datetime,
    closing_soon_days: int = 7,
) -> OpportunityLifecycleStatus:
    """Classify deadline state; a date-only deadline remains valid through that UTC day."""
    if deadline is None:
        return OpportunityLifecycleStatus.UNKNOWN

    checked_at = now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)
    deadline_at = deadline.replace(tzinfo=UTC) if deadline.tzinfo is None else deadline.astimezone(UTC)
    deadline_day = deadline_at.date()
    today = checked_at.date()

    if deadline_day < today:
        return OpportunityLifecycleStatus.EXPIRED
    if deadline_day <= (today + timedelta(days=closing_soon_days)):
        return OpportunityLifecycleStatus.CLOSING_SOON
    return OpportunityLifecycleStatus.OPEN


def _conflicting_fields(left: Opportunity, right: Opportunity) -> list[str]:
    fields = ("organizer", "deadline", "eligibility", "benefits")
    conflicts: list[str] = []
    for field in fields:
        left_value = getattr(left, field)
        right_value = getattr(right, field)
        if left_value not in (None, []) and right_value not in (None, []) and left_value != right_value:
            conflicts.append(field)
    return conflicts


def normalize_opportunities(
    items: list[Opportunity], freshness_days: int = 30
) -> NormalizeResponse:
    unique: dict[str, Opportunity] = {}
    conflicts_by_key: dict[str, set[str]] = {}
    stale_before = utc_now() - timedelta(days=freshness_days)

    for item in items:
        key = item.canonical_key
        existing = unique.get(key)
        if existing is None:
            unique[key] = item
            continue

        conflicts_by_key.setdefault(key, set()).update(_conflicting_fields(existing, item))
        existing_time = max(e.retrieved_at for e in existing.evidence)
        item_time = max(e.retrieved_at for e in item.evidence)
        if item_time > existing_time:
            unique[key] = item

    normalized: list[Opportunity] = []
    for key, item in unique.items():
        conflict_fields = sorted(conflicts_by_key.get(key, set()))
        if conflict_fields:
            item = item.model_copy(
                update={
                    "status": EvidenceStatus.CONFLICTED,
                    "conflict_fields": conflict_fields,
                }
            )
        else:
            newest_evidence = max(e.retrieved_at for e in item.evidence)
            if newest_evidence < stale_before and item.status != EvidenceStatus.CONFLICTED:
                item = item.model_copy(update={"status": EvidenceStatus.STALE})
        normalized.append(item)

    normalized.sort(key=lambda item: (-item.confidence, item.title.casefold()))
    return NormalizeResponse(
        total_received=len(items),
        total_unique=len(normalized),
        items=normalized,
    )


def analyze_opportunities(
    items: list[Opportunity],
    freshness_days: int = 30,
    *,
    now: datetime | None = None,
    trusted_source_domains: set[str] | None = None,
) -> OpportunityAnalysisResponse:
    """Normalize, verify and rank opportunities without making network calls."""
    checked_at = now or utc_now()
    if checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=UTC)

    normalized = normalize_opportunities(items, freshness_days)
    lifecycle_order = {
        OpportunityLifecycleStatus.CLOSING_SOON: 0,
        OpportunityLifecycleStatus.OPEN: 1,
        OpportunityLifecycleStatus.UNKNOWN: 2,
        OpportunityLifecycleStatus.EXPIRED: 3,
    }
    status_order = {
        ClaimStatus.VERIFIED: 0,
        ClaimStatus.UNVERIFIED: 1,
        ClaimStatus.STALE: 2,
        ClaimStatus.CONFLICTED: 3,
    }
    analyzed = [
        (
            item.model_copy(update={
                "lifecycle_status": classify_lifecycle(item.deadline, now=checked_at)
            }),
            verify_opportunity_claims(
                item,
                now=checked_at,
                freshness_days=freshness_days,
                trusted_source_domains=trusted_source_domains,
            ),
        )
        for item in normalized.items
    ]
    analyzed.sort(
        key=lambda pair: (
            lifecycle_order[pair[0].lifecycle_status],
            status_order[pair[1].status],
            -pair[0].confidence,
            pair[0].title.casefold(),
        )
    )
    ranked_items = [
        item.model_copy(update={"status": EvidenceStatus(verification.status.value)})
        for item, verification in analyzed
    ]
    ranking_explanations = [
        RankingExplanation(
            opportunity_key=item.canonical_key,
            lifecycle_status=item.lifecycle_status,
            lifecycle_priority=lifecycle_order[item.lifecycle_status],
            verification_status=verification.status,
            verification_priority=status_order[verification.status],
            confidence=item.confidence,
            rationale=(
                f"Lifecycle tier {lifecycle_order[item.lifecycle_status]} "
                f"({item.lifecycle_status.value}) is the primary ranking factor; "
                f"verification tier {status_order[verification.status]} "
                f"({verification.status.value}) is the secondary factor; "
                f"confidence {item.confidence:.3f} is tertiary; "
                "title is the deterministic final tie-breaker."
            ),
        )
        for item, verification in analyzed
    ]
    return OpportunityAnalysisResponse(
        total_received=normalized.total_received,
        total_unique=normalized.total_unique,
        items=ranked_items,
        verifications=[verification for _, verification in analyzed],
        ranking_explanations=ranking_explanations,
    )
