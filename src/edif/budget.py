"""Hard spend policy and lightweight process-local usage counters."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Protocol
from edif.config import Settings
from edif.models import ProviderMetadata

class BudgetRejected(RuntimeError):
    """Raised when an operation violates the configured spend policy."""

class UsageLedger(Protocol):
    """Reservation-first contract shared by in-memory and durable ledgers."""
    def reserve(
        self, provider: ProviderMetadata, settings: Settings, request_id: str | None = None
    ) -> int: ...
    def snapshot(self) -> dict[str, object]: ...

@dataclass(slots=True)
class SpendLedger:
    """In-memory implementation for isolated tests and local development."""
    spent_today_usd: float = 0.0
    requests_by_provider: dict[str, int] = field(default_factory=dict)

    def authorize(self, provider: ProviderMetadata, settings: Settings) -> None:
        if not provider.enabled:
            raise BudgetRejected(f"Provider '{provider.provider_id}' is disabled")
        if provider.paid and not settings.allow_paid_providers:
            raise BudgetRejected("Paid providers are disabled by policy")
        if provider.estimated_cost_usd > 0 and not settings.allow_paid_providers:
            raise BudgetRejected("Non-zero-cost operations are disabled by policy")
        projected = self.spent_today_usd + provider.estimated_cost_usd
        if projected > settings.max_daily_spend_usd:
            raise BudgetRejected(f"Daily spend ceiling exceeded: {projected:.6f} > {settings.max_daily_spend_usd:.6f} USD")

    def record(self, provider: ProviderMetadata) -> None:
        self.spent_today_usd += provider.estimated_cost_usd
        self.requests_by_provider[provider.provider_id] = self.requests_by_provider.get(provider.provider_id, 0) + 1

    def reserve(
        self, provider: ProviderMetadata, settings: Settings, request_id: str | None = None
    ) -> int:
        self.authorize(provider, settings)
        self.record(provider)
        return sum(self.requests_by_provider.values())

    def snapshot(self) -> dict[str, object]:
        return {"ledger": "in_memory_process_local", "spent_today_usd": round(self.spent_today_usd, 8), "requests_by_provider": dict(self.requests_by_provider)}
