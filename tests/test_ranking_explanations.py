from datetime import UTC, datetime, timedelta

from edif.evidence_verification import ClaimStatus
from edif.models import (
    Evidence,
    Opportunity,
    OpportunityLifecycleStatus,
    utc_now,
)
from edif.signal_radar import analyze_opportunities, classify_lifecycle


def test_ranking_explanations_match_ranked_items_and_show_primary_factor() -> None:
    now = utc_now()
    verified = Opportunity(
        title="Verified Grant",
        confidence=0.3,
        eligibility="Registered startups",
        evidence=[
            Evidence(
                source_url="https://example.org/verified-grant",
                excerpt="Registered startups may apply.",
                retrieved_at=now,
            )
        ],
    )
    unsupported = Opportunity(
        title="Unsupported Grant",
        confidence=0.99,
        eligibility="Registered startups",
        evidence=[
            Evidence(
                source_url="https://example.org/unsupported-grant",
                excerpt="Applications are open.",
                retrieved_at=now,
            )
        ],
    )

    result = analyze_opportunities([unsupported, verified])

    assert [item.title for item in result.items] == [
        "Verified Grant",
        "Unsupported Grant",
    ]
    assert len(result.ranking_explanations) == len(result.items)
    assert [
        explanation.opportunity_key
        for explanation in result.ranking_explanations
    ] == [item.canonical_key for item in result.items]
    assert [
        explanation.verification_status
        for explanation in result.ranking_explanations
    ] == [ClaimStatus.VERIFIED, ClaimStatus.UNVERIFIED]
    assert [
        explanation.verification_priority
        for explanation in result.ranking_explanations
    ] == [0, 1]
    assert result.ranking_explanations[0].confidence == 0.3
    assert "primary ranking factor" in result.ranking_explanations[0].rationale
    assert "secondary factor" in result.ranking_explanations[0].rationale


def test_lifecycle_classification_handles_deadline_boundaries() -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)

    assert classify_lifecycle(None, now=now) is OpportunityLifecycleStatus.UNKNOWN
    assert classify_lifecycle(
        now - timedelta(days=1), now=now
    ) is OpportunityLifecycleStatus.EXPIRED
    assert classify_lifecycle(
        now, now=now
    ) is OpportunityLifecycleStatus.CLOSING_SOON
    assert classify_lifecycle(
        now + timedelta(days=7), now=now
    ) is OpportunityLifecycleStatus.CLOSING_SOON
    assert classify_lifecycle(
        now + timedelta(days=8), now=now
    ) is OpportunityLifecycleStatus.OPEN


def test_expired_opportunities_rank_below_active_opportunities() -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)

    def item(title: str, deadline: datetime | None, confidence: float, excerpt: str) -> Opportunity:
        return Opportunity(
            title=title,
            deadline=deadline,
            confidence=confidence,
            evidence=[
                Evidence(
                    source_url=f"https://example.org/{title.lower().replace(' ', '-')}",
                    excerpt=excerpt,
                    retrieved_at=now,
                )
            ],
        )

    closing = item(
        "Closing Grant",
        datetime(2026, 12, 27, tzinfo=UTC),
        0.2,
        "Deadline 2026-12-27",
    )
    open_item = item(
        "Open Grant",
        datetime(2027, 1, 15, tzinfo=UTC),
        0.3,
        "Deadline 2027-01-15",
    )
    unknown = item("Unknown Grant", None, 0.4, "Applications welcome")
    expired = item(
        "Expired Grant",
        datetime(2026, 12, 25, tzinfo=UTC),
        0.99,
        "Deadline 2026-12-25",
    )

    result = analyze_opportunities([expired, unknown, open_item, closing], now=now)

    assert [opportunity.title for opportunity in result.items] == [
        "Closing Grant",
        "Open Grant",
        "Unknown Grant",
        "Expired Grant",
    ]
    assert [opportunity.lifecycle_status for opportunity in result.items] == [
        OpportunityLifecycleStatus.CLOSING_SOON,
        OpportunityLifecycleStatus.OPEN,
        OpportunityLifecycleStatus.UNKNOWN,
        OpportunityLifecycleStatus.EXPIRED,
    ]
    assert result.ranking_explanations[-1].lifecycle_priority == 3
    assert "lifecycle tier 3 (expired)" in result.ranking_explanations[-1].rationale.casefold()
