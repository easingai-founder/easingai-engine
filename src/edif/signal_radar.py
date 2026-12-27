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
from edif.trust_policy import (
    DEFAULT_TRUST_POLICY,
    TRUST_PRIORITY,
    TrustPolicy,
    evaluate_review_policy,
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


def _compute_factor_scores(
    item: Opportunity,
    lifecycle_priority: int,
    verification_priority: int,
    trust_priority: int,
    *,
    now: datetime,
) -> dict[str, float]:
    """Return normalized [0, 1] factor contributions for explainable ranking."""
    lifecycle_score = round(1.0 - (lifecycle_priority / 3.0), 3)
    verification_score = round(1.0 - (verification_priority / 3.0), 3)
    trust_score = round(1.0 - (trust_priority / 3.0), 3)
    confidence_score = round(item.confidence, 3)

    if item.deadline is None:
        deadline_urgency = 0.0
    else:
        checked_at = now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)
        deadline_at = item.deadline.replace(tzinfo=UTC) if item.deadline.tzinfo is None else item.deadline.astimezone(UTC)
        days_left = (deadline_at.date() - checked_at.date()).days
        if days_left < 0:
            deadline_urgency = 0.0
        elif days_left <= 7:
            deadline_urgency = 1.0
        elif days_left <= 30:
            deadline_urgency = 0.7
        else:
            deadline_urgency = 0.4

    scores: dict[str, float] = {
        "lifecycle": lifecycle_score,
        "verification": verification_score,
        "source_trust": trust_score,
        "confidence": confidence_score,
        "time_to_deadline": deadline_urgency,
    }
    if item.relevance_score is not None:
        scores["relevance"] = round(item.relevance_score, 3)
        composite = (
            0.30 * lifecycle_score
            + 0.25 * verification_score
            + 0.15 * trust_score
            + 0.15 * confidence_score
            + 0.15 * scores["relevance"]
        )
    else:
        composite = (
            0.35 * lifecycle_score
            + 0.30 * verification_score
            + 0.20 * trust_score
            + 0.15 * confidence_score
        )
    scores["composite"] = round(composite, 3)
    return scores


def normalize_opportunities(
    items: list[Opportunity],
    freshness_days: int = 30,
    *,
    now: datetime | None = None,
) -> NormalizeResponse:
    if freshness_days < 0:
        raise ValueError("freshness_days must be greater than or equal to zero")
    checked_at = now or utc_now()
    if checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=UTC)

    unique: dict[str, Opportunity] = {}
    conflicts_by_key: dict[str, set[str]] = {}
    stale_before = checked_at - timedelta(days=freshness_days)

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
            if newest_evidence.tzinfo is None:
                newest_evidence = newest_evidence.replace(tzinfo=UTC)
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
    trust_policy: TrustPolicy = DEFAULT_TRUST_POLICY,
) -> OpportunityAnalysisResponse:
    """Normalize, verify, route for review, and rank opportunities without network calls."""
    checked_at = now or utc_now()
    if checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=UTC)

    normalized = normalize_opportunities(items, freshness_days, now=checked_at)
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
    analyzed = []
    for item in normalized.items:
        lifecycle_status = classify_lifecycle(item.deadline, now=checked_at)
        verification = verify_opportunity_claims(
            item,
            now=checked_at,
            freshness_days=freshness_days,
            trusted_source_domains=trusted_source_domains,
            trust_policy=trust_policy,
        )
        # Only pass the strict allowlist flag into routing when caller configured one.
        claim_review_gate = bool(trusted_source_domains) and verification.human_review_required
        decision = evaluate_review_policy(
            item,
            verification_status=verification.status.value,
            trust_tier=verification.source_trust_tier,
            lifecycle_status=lifecycle_status,
            claim_human_review_required=claim_review_gate,
            policy=trust_policy,
        )
        updated_item = item.model_copy(
            update={
                "lifecycle_status": lifecycle_status,
                "status": EvidenceStatus(verification.status.value),
                "source_trust_tier": verification.source_trust_tier,
                "last_seen_at": verification.last_seen_at,
                "last_verified_at": verification.last_verified_at,
                "review_required": decision.review_required,
                "review_reasons": decision.reasons,
            }
        )
        analyzed.append((updated_item, verification, decision))

    analyzed.sort(
        key=lambda entry: (
            lifecycle_order[entry[0].lifecycle_status],
            status_order[entry[1].status],
            TRUST_PRIORITY[entry[1].source_trust_tier],
            -entry[0].confidence,
            entry[0].title.casefold(),
        )
    )
    ranked_items = [item for item, _, _ in analyzed]
    ranking_explanations = [
        RankingExplanation(
            opportunity_key=item.canonical_key,
            lifecycle_status=item.lifecycle_status,
            lifecycle_priority=lifecycle_order[item.lifecycle_status],
            verification_status=verification.status,
            verification_priority=status_order[verification.status],
            source_trust_tier=verification.source_trust_tier,
            trust_priority=TRUST_PRIORITY[verification.source_trust_tier],
            confidence=item.confidence,
            review_required=decision.review_required,
            review_reasons=decision.reasons,
            factor_scores=_compute_factor_scores(
                item,
                lifecycle_order[item.lifecycle_status],
                status_order[verification.status],
                TRUST_PRIORITY[verification.source_trust_tier],
                now=checked_at,
            ),
            rationale=(
                f"Lifecycle tier {lifecycle_order[item.lifecycle_status]} "
                f"({item.lifecycle_status.value}) is the primary ranking factor; "
                f"verification tier {status_order[verification.status]} "
                f"({verification.status.value}) is the secondary factor; "
                f"trust tier {TRUST_PRIORITY[verification.source_trust_tier]} "
                f"({verification.source_trust_tier.value}) is tertiary; "
                f"confidence {item.confidence:.3f} follows; "
                f"review_required={str(decision.review_required).lower()}; "
                "title is the deterministic final tie-breaker."
            ),
        )
        for item, verification, decision in analyzed
    ]
    return OpportunityAnalysisResponse(
        total_received=normalized.total_received,
        total_unique=normalized.total_unique,
        items=ranked_items,
        verifications=[verification for _, verification, _ in analyzed],
        ranking_explanations=ranking_explanations,
    )
