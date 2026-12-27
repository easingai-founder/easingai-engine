from edif.budget import BudgetRejected, SpendLedger
from edif.config import Settings
from edif.models import ProviderMetadata

def test_paid_provider_rejected_by_default() -> None:
    provider = ProviderMetadata(provider_id="paid", display_name="Paid", operations=["search"], paid=True, estimated_cost_usd=0.01)
    try:
        SpendLedger().authorize(provider, Settings())
    except BudgetRejected as exc:
        assert "disabled" in str(exc)
    else:
        raise AssertionError("paid provider should be rejected")

def test_zero_cost_provider_allowed_with_zero_budget() -> None:
    provider = ProviderMetadata(provider_id="free", display_name="Free", operations=["search"], paid=False, estimated_cost_usd=0)
    SpendLedger().authorize(provider, Settings())

def test_daily_ceiling_rejects_overage() -> None:
    provider = ProviderMetadata(provider_id="metered", display_name="Metered", operations=["search"], paid=False, estimated_cost_usd=0.02)
    settings = Settings(allow_paid_providers=True, max_daily_spend_usd=0.01)
    try:
        SpendLedger().authorize(provider, settings)
    except BudgetRejected as exc:
        assert "ceiling" in str(exc)
    else:
        raise AssertionError("over-budget provider should be rejected")
