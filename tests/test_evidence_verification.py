from datetime import UTC, datetime, timedelta

from edif.evidence_verification import ClaimStatus, verify_opportunity_claims
from edif.models import Evidence, Opportunity


NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def opportunity(*, excerpt: str | None, retrieved_at: datetime | None = None,
                conflict_fields: list[str] | None = None) -> Opportunity:
    return Opportunity(
        title="Free AI Hackathon",
        deadline=datetime(2026, 12, 20, tzinfo=UTC),
        eligibility="Students and early-stage founders",
        benefits=["USD 500 in cloud credits"],
        evidence=[Evidence(
            source_url="https://example.org/program",
            excerpt=excerpt,
            retrieved_at=retrieved_at or NOW,
        )],
        conflict_fields=conflict_fields or [],
    )


def test_all_claims_verified_only_when_exact_phrases_appear_in_fresh_excerpt() -> None:
    item = opportunity(
        excerpt="Deadline 2026-12-20. Students and early-stage founders. USD 500 in cloud credits."
    )
    result = verify_opportunity_claims(item, now=NOW)
    assert result.status is ClaimStatus.VERIFIED
    assert result.verified_claim_count == 3
    assert result.unverified_claim_count == 0


def test_missing_claim_support_fails_closed() -> None:
    result = verify_opportunity_claims(
        opportunity(excerpt="Join our free AI hackathon."), now=NOW
    )
    assert result.status is ClaimStatus.UNVERIFIED
    assert result.unverified_claim_count == 3
    assert all(not claim.supporting_source_urls for claim in result.claims)


def test_old_matching_excerpt_is_stale_not_verified() -> None:
    old = NOW - timedelta(days=31)
    result = verify_opportunity_claims(
        opportunity(
            excerpt="2026-12-20 Students and early-stage founders USD 500 in cloud credits",
            retrieved_at=old,
        ),
        now=NOW,
        freshness_days=30,
    )
    assert result.status is ClaimStatus.STALE
    assert result.stale_claim_count == 3


def test_existing_signal_radar_conflict_takes_precedence() -> None:
    result = verify_opportunity_claims(
        opportunity(
            excerpt="2026-12-20 Students and early-stage founders USD 500 in cloud credits",
            conflict_fields=["deadline"],
        ),
        now=NOW,
    )
    assert result.status is ClaimStatus.CONFLICTED
    assert result.conflicted_claim_count == 3


def test_empty_claim_set_is_not_implicitly_verified() -> None:
    item = Opportunity(
        title="General opportunity",
        evidence=[Evidence(source_url="https://example.org", excerpt="General details", retrieved_at=NOW)],
    )
    result = verify_opportunity_claims(item, now=NOW)
    assert result.status is ClaimStatus.UNVERIFIED
    assert result.claims == []



def test_short_claim_does_not_match_inside_an_unrelated_word() -> None:
    item = opportunity(excerpt="The programme said it supports founders.")
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})

    result = verify_opportunity_claims(item, now=NOW)

    assert result.status is ClaimStatus.UNVERIFIED
    assert result.claims[0].status is ClaimStatus.UNVERIFIED
    assert result.claims[0].supporting_source_urls == []


def test_short_claim_matches_as_a_complete_token() -> None:
    item = opportunity(excerpt="AI founders can apply.")
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})

    result = verify_opportunity_claims(item, now=NOW)

    assert result.status is ClaimStatus.VERIFIED
    assert result.claims[0].status is ClaimStatus.VERIFIED


def test_future_dated_matching_excerpt_is_not_verified() -> None:
    future = NOW + timedelta(seconds=1)
    item = opportunity(excerpt="AI founders can apply.", retrieved_at=future)
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})

    result = verify_opportunity_claims(item, now=NOW)

    assert result.status is ClaimStatus.UNVERIFIED
    assert result.unverified_claim_count == 1
    assert result.claims[0].supporting_source_urls == []
    assert "later than the verification time" in result.claims[0].reason

def test_negative_freshness_window_is_rejected() -> None:
    item = opportunity(excerpt="AI founders can apply.")
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})

    try:
        verify_opportunity_claims(item, now=NOW, freshness_days=-1)
    except ValueError as exc:
        assert str(exc) == "freshness_days must be greater than or equal to zero"
    else:
        raise AssertionError("negative freshness window must be rejected")



def test_matching_unassessed_source_requires_human_review() -> None:
    item = opportunity(excerpt="AI founders can apply.")
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})

    result = verify_opportunity_claims(item, now=NOW)

    assert result.status is ClaimStatus.VERIFIED
    assert result.claims[0].source_trust_tier.value == "unassessed"
    assert result.claims[0].human_review_required is True
    assert result.human_review_required is True


def test_explicit_trusted_domain_satisfies_source_review_gate() -> None:
    item = opportunity(excerpt="AI founders can apply.")
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})

    result = verify_opportunity_claims(
        item,
        now=NOW,
        trusted_source_domains={"example.org"},
    )

    assert result.status is ClaimStatus.VERIFIED
    assert result.claims[0].source_trust_tier.value == "trusted"
    assert result.claims[0].human_review_required is False
    assert result.human_review_required is False


def test_trusted_domain_matches_subdomains_but_not_lookalikes() -> None:
    item = opportunity(excerpt="AI founders can apply.")
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})
    item = item.model_copy(update={"evidence": [
        item.evidence[0].model_copy(update={"source_url": "https://apply.example.org/program"})
    ]})

    trusted = verify_opportunity_claims(item, now=NOW, trusted_source_domains={"example.org"})
    lookalike = verify_opportunity_claims(
        item,
        now=NOW,
        trusted_source_domains={"example.org.attacker.test"},
    )

    assert trusted.claims[0].source_trust_tier.value == "trusted"
    assert lookalike.claims[0].source_trust_tier.value == "unassessed"
    assert lookalike.human_review_required is True


def test_mixed_trusted_and_unassessed_sources_still_require_review() -> None:
    item = opportunity(excerpt="AI founders can apply.")
    item = item.model_copy(update={"eligibility": "AI", "deadline": None, "benefits": []})
    second = item.evidence[0].model_copy(
        update={"source_url": "https://unrated.example.net/program"}
    )
    item = item.model_copy(update={"evidence": [item.evidence[0], second]})

    result = verify_opportunity_claims(
        item,
        now=NOW,
        trusted_source_domains={"example.org"},
    )

    assert result.claims[0].source_trust_tier.value == "unassessed"
    assert result.claims[0].human_review_required is True
    assert result.human_review_required is True
