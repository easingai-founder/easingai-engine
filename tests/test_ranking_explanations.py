from datetime import timedelta

from edif.evidence_verification import ClaimStatus
from edif.models import Evidence, Opportunity, utc_now
from edif.signal_radar import analyze_opportunities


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
