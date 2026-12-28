"""Runtime configuration with deny-by-default billing and trust controls."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field


_DOMAIN_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def _parse_domain_list(raw: str) -> frozenset[str]:
    """Parse comma-separated DNS hostnames; reject URLs and malformed entries."""
    domains: set[str] = set()
    for part in raw.split(","):
        cleaned = part.strip().casefold().rstrip(".").removeprefix("www.")
        if not cleaned:
            continue
        if (
            len(cleaned) > 253
            or "." not in cleaned
            or any(not _DOMAIN_LABEL.fullmatch(label) for label in cleaned.split("."))
        ):
            raise ValueError(f"Invalid trusted source domain: {part.strip()!r}")
        domains.add(cleaned)
    return frozenset(domains)


@dataclass(frozen=True, slots=True)
class Settings:
    environment: str = "development"
    allow_paid_providers: bool = False
    max_daily_spend_usd: float = 0.0
    request_timeout_seconds: float = 10.0
    log_level: str = "INFO"
    trusted_source_domains: frozenset[str] = field(default_factory=frozenset)
    official_domains: frozenset[str] = field(default_factory=frozenset)
    verified_aggregator_domains: frozenset[str] = field(default_factory=frozenset)
    community_domains: frozenset[str] = field(default_factory=frozenset)
    min_confidence_without_review: float = 0.7
    circuit_breaker_failure_threshold: int = 3
    circuit_breaker_recovery_seconds: float = 60.0

    @classmethod
    def from_env(cls) -> Settings:
        raw_budget = float(os.getenv("EDIF_MAX_DAILY_SPEND_USD", "0"))
        raw_timeout = float(os.getenv("EDIF_REQUEST_TIMEOUT_SECONDS", "10"))
        raw_min_conf = float(os.getenv("EDIF_MIN_CONFIDENCE_WITHOUT_REVIEW", "0.7"))
        raw_cb_failures = int(os.getenv("EDIF_CIRCUIT_BREAKER_FAILURE_THRESHOLD", "3"))
        raw_cb_recovery = float(os.getenv("EDIF_CIRCUIT_BREAKER_RECOVERY_SECONDS", "60"))
        if raw_budget < 0:
            raise ValueError("EDIF_MAX_DAILY_SPEND_USD cannot be negative")
        if raw_timeout <= 0:
            raise ValueError("EDIF_REQUEST_TIMEOUT_SECONDS must be positive")
        if not 0.0 <= raw_min_conf <= 1.0:
            raise ValueError("EDIF_MIN_CONFIDENCE_WITHOUT_REVIEW must be between 0 and 1")
        if raw_cb_failures < 1:
            raise ValueError("EDIF_CIRCUIT_BREAKER_FAILURE_THRESHOLD must be at least 1")
        if raw_cb_recovery <= 0:
            raise ValueError("EDIF_CIRCUIT_BREAKER_RECOVERY_SECONDS must be positive")
        return cls(
            environment=os.getenv("EDIF_ENV", "development"),
            allow_paid_providers=os.getenv("EDIF_ALLOW_PAID_PROVIDERS", "false").lower()
            in {"1", "true", "yes"},
            max_daily_spend_usd=raw_budget,
            request_timeout_seconds=raw_timeout,
            log_level=os.getenv("EDIF_LOG_LEVEL", "INFO").upper(),
            trusted_source_domains=_parse_domain_list(
                os.getenv("EDIF_TRUSTED_SOURCE_DOMAINS", "")
            ),
            official_domains=_parse_domain_list(os.getenv("EDIF_OFFICIAL_DOMAINS", "")),
            verified_aggregator_domains=_parse_domain_list(
                os.getenv("EDIF_VERIFIED_AGGREGATOR_DOMAINS", "")
            ),
            community_domains=_parse_domain_list(os.getenv("EDIF_COMMUNITY_DOMAINS", "")),
            min_confidence_without_review=raw_min_conf,
            circuit_breaker_failure_threshold=raw_cb_failures,
            circuit_breaker_recovery_seconds=raw_cb_recovery,
        )
