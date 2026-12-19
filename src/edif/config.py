"""Runtime configuration with deny-by-default billing controls."""
from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class Settings:
    environment: str = "development"
    allow_paid_providers: bool = False
    max_daily_spend_usd: float = 0.0
    request_timeout_seconds: float = 10.0
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        raw_budget = float(os.getenv("EDIF_MAX_DAILY_SPEND_USD", "0"))
        raw_timeout = float(os.getenv("EDIF_REQUEST_TIMEOUT_SECONDS", "10"))
        if raw_budget < 0:
            raise ValueError("EDIF_MAX_DAILY_SPEND_USD cannot be negative")
        if raw_timeout <= 0:
            raise ValueError("EDIF_REQUEST_TIMEOUT_SECONDS must be positive")
        return cls(
            environment=os.getenv("EDIF_ENV", "development"),
            allow_paid_providers=os.getenv("EDIF_ALLOW_PAID_PROVIDERS", "false").lower() in {"1", "true", "yes"},
            max_daily_spend_usd=raw_budget,
            request_timeout_seconds=raw_timeout,
            log_level=os.getenv("EDIF_LOG_LEVEL", "INFO").upper(),
        )
