"""Durable SQLite usage reservations with atomic daily budget enforcement."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from edif.budget import BudgetRejected
from edif.config import Settings
from edif.models import ProviderMetadata


class SQLiteSpendLedger:
    """Single-host durable ledger; reserve() atomically accounts before provider I/O.

    Reservations are conservative: a failed upstream call still consumes the
    reserved estimate. This avoids overspending when a process crashes mid-call.
    """

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS usage_reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usage_date TEXT NOT NULL,
                    provider_id TEXT NOT NULL,
                    request_id TEXT,
                    estimated_cost_micros INTEGER NOT NULL CHECK (estimated_cost_micros >= 0),
                    created_at TEXT NOT NULL
                )
                """
            )
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(usage_reservations)")}
            if "request_id" not in columns:
                connection.execute("ALTER TABLE usage_reservations ADD COLUMN request_id TEXT")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_usage_date ON usage_reservations(usage_date)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _micros(cost_usd: float) -> int:
        return int(round(cost_usd * 1_000_000))

    def reserve(
        self, provider: ProviderMetadata, settings: Settings, request_id: str | None = None
    ) -> int:
        """Atomically validate policy and reserve estimated cost for today's UTC budget."""
        if not provider.enabled:
            raise BudgetRejected(f"Provider '{provider.provider_id}' is disabled")
        if provider.paid and not settings.allow_paid_providers:
            raise BudgetRejected("Paid providers are disabled by policy")
        cost = self._micros(provider.estimated_cost_usd)
        if cost > 0 and not settings.allow_paid_providers:
            raise BudgetRejected("Non-zero-cost operations are disabled by policy")

        usage_date = datetime.now(UTC).date().isoformat()
        now = datetime.now(UTC).isoformat()
        ceiling = self._micros(settings.max_daily_spend_usd)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT COALESCE(SUM(estimated_cost_micros), 0) AS spent "
                "FROM usage_reservations WHERE usage_date = ?",
                (usage_date,),
            ).fetchone()
            spent_value = row["spent"]
            spent = 0 if spent_value is None else spent_value
            projected = spent + cost
            if projected > ceiling:
                connection.rollback()
                raise BudgetRejected(
                    f"Daily spend ceiling exceeded: {projected / 1_000_000:.6f} > "
                    f"{ceiling / 1_000_000:.6f} USD"
                )
            cursor = connection.execute(
                "INSERT INTO usage_reservations "
                "(usage_date, provider_id, request_id, estimated_cost_micros, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (usage_date, provider.provider_id, request_id, cost, now),
            )
            reservation_id = cursor.lastrowid
            if reservation_id is None:
                connection.rollback()
                raise RuntimeError("SQLite did not return a reservation ID")
            connection.commit()
            return reservation_id

    def reservation_history(self, limit: int = 50) -> list[dict[str, object]]:
        """Return newest reservation records without exposing provider secrets."""
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, usage_date, provider_id, request_id, estimated_cost_micros, created_at "
                "FROM usage_reservations ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "reservation_id": int(row["id"]),
                "usage_date_utc": str(row["usage_date"]),
                "provider_id": str(row["provider_id"]),
                "request_id": str(row["request_id"]) if row["request_id"] is not None else None,
                "estimated_cost_usd": int(row["estimated_cost_micros"]) / 1_000_000,
                "created_at": str(row["created_at"]),
            }
            for row in rows
        ]

    def snapshot(self) -> dict[str, object]:
        """Return today's UTC spend and per-provider reservation counts."""
        usage_date = datetime.now(UTC).date().isoformat()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT provider_id, SUM(estimated_cost_micros) AS spent, COUNT(*) AS requests "
                "FROM usage_reservations WHERE usage_date = ? GROUP BY provider_id",
                (usage_date,),
            ).fetchall()
        spent = 0
        for row in rows:
            provider_spent = row["spent"]
            if isinstance(provider_spent, int):
                spent += provider_spent
        return {
            "ledger": "sqlite_durable_single_host",
            "usage_date_utc": usage_date,
            "spent_today_usd": spent / 1_000_000,
            "requests_by_provider": {row["provider_id"]: int(row["requests"]) for row in rows},
        }
