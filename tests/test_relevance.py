from datetime import UTC, datetime

from fastapi.testclient import TestClient

from edif.api import app
from edif.models import Evidence, Opportunity, OpportunityCategory
from edif.relevance import (
    EligibilityMatchStatus,
    OrganizationProfile,
    score_opportunity_fit,
)

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


def _opp(
    title: str,
    *,
    category: OpportunityCategory = OpportunityCategory.CREDITS,
    geography: str | None = "India",
    eligibility: str | None = "Early-stage AI startups",
) -> Opportunity:
    return Opportunity(
        title=title,
        category=category,
        geography=geography,
        eligibility=eligibility,
        evidence=[Evidence(source_url="https://example.org/item", retrieved_at=NOW)],
    )


def test_fit_score_rewards_matching_profile_and_penalizes_geography_mismatch() -> None:
    profile = OrganizationProfile(
        name="EasingAI",
        stage="early-stage",
        geographies=["India"],
        sectors=["AI"],
        preferred_categories=[OpportunityCategory.CREDITS, OpportunityCategory.GRANT],
        keywords=["startups"],
    )

    strong = score_opportunity_fit(_opp("Cloud AI Credits"), profile)
    weak = score_opportunity_fit(
        _opp("EU Only Hackathon", category=OpportunityCategory.HACKATHON, geography="Germany"),
        profile,
    )

    assert strong.eligibility_match is EligibilityMatchStatus.MATCH
    assert strong.relevance_score == 1.0
    assert weak.eligibility_match is EligibilityMatchStatus.MISMATCH
    assert weak.relevance_score < strong.relevance_score


def test_fit_score_handles_global_geography_and_empty_profile() -> None:
    global_opp = _opp("Global Credits", geography="Global")
    assert (
        score_opportunity_fit(
            global_opp, OrganizationProfile(geographies=["India"])
        ).eligibility_match
        is EligibilityMatchStatus.MATCH
    )

    neutral = score_opportunity_fit(_opp("Anything", geography=None, eligibility=None), OrganizationProfile())
    assert neutral.relevance_score == 0.5
    assert neutral.eligibility_match is EligibilityMatchStatus.UNKNOWN


def test_score_fit_api_endpoint() -> None:
    payload = {
        "profile": {
            "stage": "early-stage",
            "geographies": ["India"],
            "sectors": ["AI"],
            "preferred_categories": ["credits"],
        },
        "items": [_opp("AI Startup Credits").model_dump(mode="json")],
    }
    with TestClient(app) as client:
        response = client.post("/v1/opportunities/score-fit", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["assessments"][0]["eligibility_match"] == "match"
