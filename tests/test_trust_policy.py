from datetime import UTC, datetime, timedelta

import pytest

from edif.evidence_verification import ClaimStatus, verify_opportunity_claims
from edif.models import (
    Evidence,
    Opportunity,
    OpportunityCategory,
    SourceAuthorityTier,
)
from edif.signal_radar import analyze_opportunities, normalize_opportunities
from edif.trust_policy import TrustPolicy, evaluate_review_policy

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


def test_trust_policy_classifies_official_configured_and_unknown_domains() -> None:
    policy = TrustPolicy(
        official_domains=frozenset({"cloud.example"}),
        verified_aggregator_domains=frozenset({"grants.example"}),
        community_domains=frozenset({"forum.example"}),
    )

    assert policy.classify_url("https://startupindia.gov.in/program") is SourceAuthorityTier.OFFICIAL
    assert policy.classify_url("https://www.grants.edu/fellowship") is SourceAuthorityTier.OFFICIAL
    assert policy.classify_url("https://sub.cloud.example/credits") is SourceAuthorityTier.OFFICIAL
    assert policy.classify_url("https://grants.example/list") is SourceAuthorityTier.VERIFIED_AGGREGATOR
    assert policy.classify_url("https://forum.example/post/123") is SourceAuthorityTier.COMMUNITY
    assert policy.classify_url("https://random-blog.org/post") is SourceAuthorityTier.UNKNOWN


def test_trust_policy_ignores_future_dated_evidence_and_validates_threshold() -> None:
    policy = TrustPolicy()
    future_official = Evidence(
        source_url="https://program.gov/grant",
        excerpt="Official grant",
        retrieved_at=NOW + timedelta(minutes=5),
    )

    assert policy.classify_evidence([future_official], now=NOW) is SourceAuthorityTier.UNKNOWN
    with pytest.raises(ValueError, match="between 0.0 and 1.0"):
        TrustPolicy(min_confidence_without_review=1.5)


def test_verified_official_outranks_verified_unknown_and_sets_provenance_timestamps() -> None:
    deadline = NOW + timedelta(days=5)
    excerpt = f"Deadline {deadline.date().isoformat()}. Founders. USD 1000 credits."

    official = Opportunity(
        title="Official Grant",
        category=OpportunityCategory.GRANT,
        deadline=deadline,
        eligibility="Founders",
        benefits=["USD 1000 credits"],
        confidence=0.85,
        evidence=[
            Evidence(
                source_url="https://grants.gov.in/official",
                excerpt=excerpt,
                retrieved_at=NOW - timedelta(hours=2),
            )
        ],
    )
    unknown = Opportunity(
        title="Unknown Grant",
        category=OpportunityCategory.GRANT,
        deadline=deadline,
        eligibility="Founders",
        benefits=["USD 1000 credits"],
        confidence=0.95,
        evidence=[
            Evidence(
                source_url="https://example.org/unknown",
                excerpt=excerpt,
                retrieved_at=NOW - timedelta(hours=1),
            )
        ],
    )

    result = analyze_opportunities([unknown, official], now=NOW)

    assert [item.title for item in result.items] == ["Official Grant", "Unknown Grant"]
    official_item, unknown_item = result.items
    assert official_item.source_trust_tier is SourceAuthorityTier.OFFICIAL
    assert official_item.last_verified_at == NOW
    assert official_item.last_seen_at == NOW - timedelta(hours=2)
    assert official_item.review_required is False
    assert official_item.review_reasons == []

    assert unknown_item.source_trust_tier is SourceAuthorityTier.UNKNOWN
    assert unknown_item.review_required is True
    assert "low_trust_source:unknown" in unknown_item.review_reasons
    assert "high_impact_non_official:grant" in unknown_item.review_reasons

    assert result.ranking_explanations[0].trust_priority == 0
    assert result.ranking_explanations[1].trust_priority == 3
    assert "composite" in result.ranking_explanations[0].factor_scores
    assert result.ranking_explanations[0].factor_scores["source_trust"] == 1.0


def test_weakest_supporting_source_determines_verified_trust_tier() -> None:
    deadline = NOW + timedelta(days=10)
    item = Opportunity(
        title="Mixed Source Program",
        category=OpportunityCategory.CREDITS,
        deadline=deadline,
        eligibility="Early founders",
        benefits=["USD 500 credits"],
        confidence=0.9,
        evidence=[
            Evidence(
                source_url="https://agency.gov/program",
                excerpt=f"Deadline {deadline.date().isoformat()}. Early founders.",
                retrieved_at=NOW,
            ),
            Evidence(
                source_url="https://blog.example.org/rumor",
                excerpt="USD 500 credits.",
                retrieved_at=NOW,
            ),
        ],
    )

    verification = verify_opportunity_claims(item, now=NOW)

    assert verification.status is ClaimStatus.VERIFIED
    assert verification.source_trust_tier is SourceAuthorityTier.UNKNOWN


def test_review_policy_flags_conflicts_low_confidence_and_unknown_deadline() -> None:
    item = Opportunity(
        title="Risky Program",
        category=OpportunityCategory.CREDITS,
        confidence=0.4,
        conflict_fields=["deadline"],
        evidence=[Evidence(source_url="https://example.org/risky", retrieved_at=NOW)],
    )
    decision = evaluate_review_policy(
        item,
        verification_status="conflicted",
        trust_tier=SourceAuthorityTier.UNKNOWN,
        lifecycle_status=item.lifecycle_status,
        claim_human_review_required=True,
    )

    assert decision.review_required is True
    assert "conflicted_fields:deadline" in decision.reasons
    assert "unassessed_supporting_source" in decision.reasons
    assert "deadline_unknown" in decision.reasons
    assert "low_trust_source:unknown" in decision.reasons
    assert any(r.startswith("low_confidence:") for r in decision.reasons)
    assert "high_impact_non_official:credits" in decision.reasons


def test_normalize_opportunities_uses_injected_now_and_rejects_negative_window() -> None:
    old_evidence = Evidence(
        source_url="https://example.org/old",
        retrieved_at=NOW - timedelta(days=10),
    )
    item = Opportunity(title="Clock Test", evidence=[old_evidence])

    fresh = normalize_opportunities([item], freshness_days=15, now=NOW)
    stale = normalize_opportunities([item], freshness_days=5, now=NOW)

    assert fresh.items[0].status.value == "unverified"
    assert stale.items[0].status.value == "stale"
    with pytest.raises(ValueError, match="freshness_days must be greater than or equal to zero"):
        normalize_opportunities([item], freshness_days=-1, now=NOW)
