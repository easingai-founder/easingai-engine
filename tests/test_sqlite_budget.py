from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from edif.budget import BudgetRejected
from edif.config import Settings
from edif.models import ProviderMetadata
from edif.sqlite_budget import SQLiteSpendLedger


def provider(cost: float = 0.01) -> ProviderMetadata:
    return ProviderMetadata(
        provider_id="fixture-provider",
        display_name="Fixture provider",
        operations=["search"],
        paid=False,
        estimated_cost_usd=cost,
    )


def test_sqlite_ledger_persists_reservations_and_usage(tmp_path) -> None:
    path = tmp_path / "usage.sqlite3"
    first = SQLiteSpendLedger(path)
    reservation_id = first.reserve(provider(0), Settings())
    assert reservation_id > 0
    second = SQLiteSpendLedger(path)
    snapshot = second.snapshot()
    assert snapshot["ledger"] == "sqlite_durable_single_host"
    assert snapshot["spent_today_usd"] == 0
    assert snapshot["requests_by_provider"] == {"fixture-provider": 1}


def test_sqlite_ledger_rejects_nonzero_cost_under_zero_dollar_policy(tmp_path) -> None:
    ledger = SQLiteSpendLedger(tmp_path / "usage.sqlite3")
    with pytest.raises(BudgetRejected, match="Non-zero-cost"):
        ledger.reserve(provider(), Settings())


def test_sqlite_reservations_are_atomic_under_concurrency(tmp_path) -> None:
    ledger = SQLiteSpendLedger(tmp_path / "usage.sqlite3")
    settings = Settings(allow_paid_providers=True, max_daily_spend_usd=0.01)
    barrier = Barrier(2)

    def attempt() -> bool:
        barrier.wait()
        try:
            ledger.reserve(provider(), settings)
            return True
        except BudgetRejected:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))

    assert sorted(results) == [False, True]
    snapshot = ledger.snapshot()
    assert snapshot["spent_today_usd"] == 0.01
