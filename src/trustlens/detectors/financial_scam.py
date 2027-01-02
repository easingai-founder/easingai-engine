"""Offline, explainable indicators for consumer-facing financial scam screening.

Findings are risk indicators, not legal, regulatory, or investment determinations.
All offsets are zero-based Python string offsets into the exact submitted text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FinancialScamFinding:
    """One rule hit with an exact source-text span."""

    rule_id: str
    category: str
    severity: str
    start_char: int
    end_char: int
    matched_text: str
    explanation: str


@dataclass(frozen=True, slots=True)
class RegulatoryClaim:
    """A self-declared regulator identifier; never a verified registration."""

    regulator: str
    identifier: str
    status: str
    start_char: int
    end_char: int
    matched_text: str


@dataclass(frozen=True, slots=True)
class FinancialScamAssessment:
    """Deterministic rule assessment and consumer-safe next steps."""

    findings: tuple[FinancialScamFinding, ...]
    checklist: tuple[str, ...]
    regulatory_claims: tuple[RegulatoryClaim, ...] = ()
    disclaimer: str = (
        "These are risk indicators, not proof of fraud or a legal determination. "
        "Verify independently and seek qualified human review; this is not financial advice."
    )


_RULES: tuple[tuple[str, str, str, re.Pattern[str], str], ...] = (
    (
        "guaranteed_returns",
        "unrealistic_returns",
        "high",
        re.compile(
            r"\\b(?:guaranteed\\s+(?:returns?|profits?)|risk[- ]free\\s+"
            r"(?:returns?|investment)|double\\s+your\\s+money|"
            r"\\d{1,3}(?:\\.\\d+)?\\s*%\\s*(?:daily|per\\s+day|weekly|per\\s+week))\\b",
            re.IGNORECASE,
        ),
        "Guaranteed or unusually frequent returns are a material risk indicator.",
    ),
    (
        "off_platform_funnel",
        "off_platform_contact",
        "medium",
        re.compile(
            r"\\b(?:join\\s+(?:our\\s+)?(?:telegram|whatsapp)\\s+"
            r"(?:group|channel)|dm\\s+(?:me|us)\\s+to\\s+join|"
            r"download\\s+(?:our\\s+)?(?:private\\s+)?apk)\\b",
            re.IGNORECASE,
        ),
        "The message directs users to private channels or sideloaded software.",
    ),
    (
        "urgency_or_advance_fee",
        "pressure_or_advance_fee",
        "medium",
        re.compile(
            r"\\b(?:limited\\s+seats|last\\s+chance|pay\\s+(?:a\\s+)?"
            r"(?:registration|withdrawal|tax|unlock)\\s+fee|"
            r"fee\\s+to\\s+unlock\\s+(?:your\\s+)?(?:funds|withdrawal))\\b",
            re.IGNORECASE,
        ),
        "Artificial urgency or a fee demanded to release funds warrants independent checks.",
    ),
    (
        "personal_payment_route",
        "unusual_payment_channel",
        "high",
        re.compile(
            r"\\b(?:pay\\s+via\\s+gift\\s+card|send\\s+(?:crypto|bitcoin|"
            r"usdt)\\s+to|transfer\\s+to\\s+my\\s+personal\\s+account)\\b",
            re.IGNORECASE,
        ),
        "Payment to personal accounts, gift cards, or specified crypto wallets is a risk indicator.",
    ),
)

_REGULATORY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "SEBI",
        re.compile(
            r"\\bSEBI\\s*(?:registration|registered|reg\\.?\\s*no\\.?|"
            r"registration\\s*(?:no\\.?|number))\\s*[:#-]?\\s*"
            r"(?P<identifier>[A-Z0-9][A-Z0-9/-]{3,})\\b",
            re.IGNORECASE,
        ),
    ),
    (
        "RBI",
        re.compile(
            r"\\bRBI\\s*(?:registration|registered|reg\\.?\\s*no\\.?|"
            r"registration\\s*(?:no\\.?|number))\\s*[:#-]?\\s*"
            r"(?P<identifier>[A-Z0-9][A-Z0-9/-]{3,})\\b",
            re.IGNORECASE,
        ),
    ),
    (
        "FCA",
        re.compile(
            r"\\bFCA\\s*(?:FRN|registration\\s*(?:no\\.?|number))"
            r"\\s*[:#-]?\\s*(?P<identifier>\\d{4,8})\\b",
            re.IGNORECASE,
        ),
    ),
    (
        "SEC",
        re.compile(
            r"\\bSEC\\s*(?:CRD|file|registration\\s*(?:no\\.?|number))"
            r"\\s*[:#-]?\\s*(?P<identifier>\\d{4,10})\\b",
            re.IGNORECASE,
        ),
    ),
)

_CHECKLIST_BY_RULE = {
    "guaranteed_returns": "Treat guaranteed or unusually frequent returns skeptically; independently verify the product and risks.",
    "off_platform_funnel": "Do not install private APKs or rely on Telegram/WhatsApp claims; verify through the provider's independently located official website.",
    "urgency_or_advance_fee": "Do not pay registration, tax, withdrawal, or unlock fees to release an investment; contact the institution using independently verified details.",
    "personal_payment_route": "Do not send funds to personal accounts, gift cards, or crypto wallets until the recipient and payment route are independently verified.",
}


def analyze_financial_text(text: str) -> FinancialScamAssessment:
    """Extract deterministic risk indicators and unverified regulatory claims."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text.strip():
        return FinancialScamAssessment(findings=(), checklist=())

    findings: list[FinancialScamFinding] = []
    for rule_id, category, severity, pattern, explanation in _RULES:
        for match in pattern.finditer(text):
            findings.append(
                FinancialScamFinding(
                    rule_id=rule_id,
                    category=category,
                    severity=severity,
                    start_char=match.start(),
                    end_char=match.end(),
                    matched_text=match.group(0),
                    explanation=explanation,
                )
            )
    findings.sort(key=lambda item: (item.start_char, item.end_char, item.rule_id))

    claims: list[RegulatoryClaim] = []
    for regulator, pattern in _REGULATORY_PATTERNS:
        for match in pattern.finditer(text):
            claims.append(
                RegulatoryClaim(
                    regulator=regulator.upper(),
                    identifier=match.group("identifier"),
                    status="unverified_claim",
                    start_char=match.start(),
                    end_char=match.end(),
                    matched_text=match.group(0),
                )
            )
    claims.sort(key=lambda item: (item.start_char, item.end_char, item.regulator))

    checklist = [
        _CHECKLIST_BY_RULE[rule_id]
        for rule_id in dict.fromkeys(item.rule_id for item in findings)
    ]
    if claims:
        checklist.append(
            "Treat every self-declared regulator or registration number as unverified; "
            "check it independently on the regulator's official register and confirm "
            "the legal entity, permissions, and official domain."
        )
    return FinancialScamAssessment(
        findings=tuple(findings),
        checklist=tuple(checklist),
        regulatory_claims=tuple(claims),
    )
