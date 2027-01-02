"""Offline fixtures for TL-019 financial-scam and registration-claim extraction."""
import pytest

from trustlens.detectors.financial_scam import analyze_financial_text


@pytest.mark.parametrize(
    ("text", "rule_id"),
    [
        ("Guaranteed returns of 12% daily", "guaranteed_returns"),
        ("Join our Telegram group today", "off_platform_funnel"),
        ("Pay a withdrawal fee to unlock your funds", "urgency_or_advance_fee"),
        ("Transfer to my personal account", "personal_payment_route"),
        ("Pay via gift card", "personal_payment_route"),
    ],
)
def test_suspicious_financial_claims_are_flagged_with_exact_spans(
    text: str, rule_id: str
) -> None:
    result = analyze_financial_text(text)
    finding = next(item for item in result.findings if item.rule_id == rule_id)
    assert text[finding.start_char : finding.end_char] == finding.matched_text
    assert finding.severity in {"medium", "high"}
    assert result.checklist


@pytest.mark.parametrize(
    "text",
    [
        "This is financial education, not investment advice. Returns are not guaranteed.",
        "Learn how diversified index funds work. Capital is at risk.",
        "Past performance does not guarantee future results.",
        "Consult a qualified adviser before making an investment decision.",
        "",
    ],
)
def test_benign_education_and_disclaimers_do_not_trigger_rules(text: str) -> None:
    assert analyze_financial_text(text).findings == ()


@pytest.mark.parametrize(
    ("text", "regulator", "identifier"),
    [
        ("SEBI registration no. INZ000123456", "SEBI", "INZ000123456"),
        ("RBI registered no. NBFC-1234", "RBI", "NBFC-1234"),
        ("FCA FRN 123456", "FCA", "123456"),
        ("SEC CRD 1234567", "SEC", "1234567"),
    ],
)
def test_regulatory_identifiers_are_extracted_but_never_verified(
    text: str, regulator: str, identifier: str
) -> None:
    result = analyze_financial_text(text)
    assert len(result.regulatory_claims) == 1
    claim = result.regulatory_claims[0]
    assert claim.regulator == regulator
    assert claim.identifier == identifier
    assert claim.status == "unverified_claim"
    assert text[claim.start_char : claim.end_char] == claim.matched_text
    assert "official register" in result.checklist[-1]


def test_regulatory_claim_without_registry_adapter_is_not_verified() -> None:
    text = "Our broker is SEBI registration no. INZ000123456."
    claim = analyze_financial_text(text).regulatory_claims[0]
    assert claim.status != "verified"
    assert claim.status == "unverified_claim"


def test_multiple_rules_are_deterministic_and_checklist_is_deduplicated() -> None:
    text = "Guaranteed returns. Join our Telegram group. Pay via gift card."
    first = analyze_financial_text(text)
    second = analyze_financial_text(text)
    assert first == second
    assert {item.rule_id for item in first.findings} == {
        "guaranteed_returns",
        "off_platform_funnel",
        "personal_payment_route",
    }
    assert len(first.checklist) == 3


def test_non_string_input_is_rejected() -> None:
    with pytest.raises(TypeError, match="text must be a string"):
        analyze_financial_text(None)  # type: ignore[arg-type]
