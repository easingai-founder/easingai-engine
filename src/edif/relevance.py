"""Deterministic, explainable eligibility and relevance scoring for Signal Radar."""
from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from edif.models import Opportunity, OpportunityCategory


class EligibilityMatchStatus(StrEnum):
    MATCH = "match"
    PARTIAL = "partial"
    MISMATCH = "mismatch"
    UNKNOWN = "unknown"


class OrganizationProfile(BaseModel):
    """Caller-supplied profile used to evaluate opportunity fit without inventing facts."""

    model_config = ConfigDict(str_strip_whitespace=True)
    name: str | None = Field(default=None, max_length=120)
    stage: str | None = Field(default=None, max_length=80)
    geographies: list[str] = Field(default_factory=list, max_length=20)
    sectors: list[str] = Field(default_factory=list, max_length=20)
    preferred_categories: list[OpportunityCategory] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list, max_length=30)


class FitAssessment(BaseModel):
    """Auditable fit assessment linking an opportunity to an organization profile."""

    model_config = ConfigDict(frozen=True)
    opportunity_key: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    eligibility_match: EligibilityMatchStatus
    matched_criteria: list[str] = Field(default_factory=list)
    unmatched_criteria: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


def _phrase_present(phrase: str, text: str) -> bool:
    norm_phrase = " ".join(re.findall(r"[a-z0-9]+", phrase.casefold()))
    norm_text = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
    return bool(norm_phrase) and f" {norm_phrase} " in f" {norm_text} "


def score_opportunity_fit(
    opportunity: Opportunity, profile: OrganizationProfile
) -> FitAssessment:
    """Compute a transparent [0, 1] fit score using only explicitly provided fields."""
    matched: list[str] = []
    unmatched: list[str] = []
    reasons: list[str] = []

    components: list[tuple[float, float]] = []  # (weight, score)
    opp_text = " ".join(
        filter(
            None,
            [
                opportunity.title,
                opportunity.organizer,
                opportunity.eligibility,
                opportunity.geography,
                " ".join(opportunity.benefits),
            ],
        )
    )

    # 1. Category alignment
    if profile.preferred_categories:
        if opportunity.category in profile.preferred_categories:
            matched.append(f"category:{opportunity.category.value}")
            components.append((0.25, 1.0))
        else:
            unmatched.append(f"category:{opportunity.category.value}")
            components.append((0.25, 0.2))

    # 2. Geography match
    if profile.geographies:
        if not opportunity.geography:
            reasons.append("geography_unknown")
            components.append((0.25, 0.5))
        elif any(
            g.casefold() in {"global", "worldwide", "remote"}
            for g in _tokenize(opportunity.geography)
        ) or any(_phrase_present(geo, opportunity.geography) for geo in profile.geographies):
            matched.append(f"geography:{opportunity.geography}")
            components.append((0.25, 1.0))
        else:
            unmatched.append(f"geography:{opportunity.geography}")
            components.append((0.25, 0.0))

    # 3. Stage / eligibility text overlap
    eligibility_checks = 0
    eligibility_hits = 0
    if profile.stage:
        eligibility_checks += 1
        if opportunity.eligibility and _phrase_present(profile.stage, opportunity.eligibility):
            eligibility_hits += 1
            matched.append(f"stage:{profile.stage}")
        elif opportunity.eligibility:
            unmatched.append(f"stage:{profile.stage}")
        else:
            reasons.append("eligibility_unknown")

    for sector in profile.sectors:
        eligibility_checks += 1
        if _phrase_present(sector, opp_text):
            eligibility_hits += 1
            matched.append(f"sector:{sector}")
        else:
            unmatched.append(f"sector:{sector}")

    if eligibility_checks > 0:
        if not opportunity.eligibility and eligibility_hits == 0:
            components.append((0.30, 0.4))
        else:
            components.append((0.30, eligibility_hits / eligibility_checks))

    # 4. Keyword overlap
    if profile.keywords:
        keyword_hits = [kw for kw in profile.keywords if _phrase_present(kw, opp_text)]
        for kw in keyword_hits:
            matched.append(f"keyword:{kw}")
        missed = [kw for kw in profile.keywords if kw not in keyword_hits]
        if missed:
            reasons.append(f"missing_keywords:{len(missed)}")
        components.append((0.20, len(keyword_hits) / len(profile.keywords)))

    if not components:
        relevance_score = 0.5
        reasons.append("empty_profile_neutral_score")
    else:
        total_weight = sum(weight for weight, _ in components)
        relevance_score = round(
            sum(weight * score for weight, score in components) / total_weight, 3
        )

    if not opportunity.eligibility and not opportunity.geography:
        match_status = EligibilityMatchStatus.UNKNOWN
    elif any(item.startswith("geography:") for item in unmatched):
        match_status = EligibilityMatchStatus.MISMATCH
    elif unmatched and matched:
        match_status = EligibilityMatchStatus.PARTIAL
    elif matched and not unmatched:
        match_status = EligibilityMatchStatus.MATCH
    elif unmatched and not matched:
        match_status = EligibilityMatchStatus.MISMATCH
    else:
        match_status = EligibilityMatchStatus.UNKNOWN

    return FitAssessment(
        opportunity_key=opportunity.canonical_key,
        relevance_score=relevance_score,
        eligibility_match=match_status,
        matched_criteria=matched,
        unmatched_criteria=unmatched,
        reasons=reasons,
    )
