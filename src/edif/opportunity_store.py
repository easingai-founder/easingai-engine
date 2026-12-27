"""Durable single-host SQLite store for Opportunity Command Center dual-read integration.

Design guarantees (EDIF-006):
- Machine re-ingestion updates the source snapshot, verification and ranking
  without overwriting manual edits or human review decisions.
- Existing localStorage-migrated records preserve their origin metadata so
  migration is auditable and reversible.
- Every review decision is recorded in an append-only audit table.
- Date evaluation is always timezone-aware (defaults to UTC; accepts IANA zones).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field

from edif.evidence_verification import OpportunityVerification, RankingExplanation
from edif.models import Opportunity, utc_now

ALLOWED_OVERRIDE_FIELDS: frozenset[str] = frozenset(
    {
        "title",
        "organizer",
        "category",
        "geography",
        "eligibility",
        "benefits",
        "deadline",
        "notes",
    }
)


class ReviewState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_EDIT = "needs_edit"


class SourceOrigin(StrEnum):
    API = "api"
    LOCALSTORAGE_MIGRATION = "localstorage_migration"
    MANUAL = "manual"


class CommandCenterIngestRequest(BaseModel):
    """Payload for ingesting discovered or migrated opportunities."""

    items: list[Opportunity] = Field(default_factory=list, max_length=500)
    freshness_days: int = Field(default=30, ge=1, le=365)
    source_origin: SourceOrigin = SourceOrigin.API
    timezone: str = Field(default="UTC", max_length=64)


class ReviewActionRequest(BaseModel):
    """Human approval or edit action on a stored opportunity."""

    state: ReviewState
    reviewer: str = Field(min_length=1, max_length=120)
    note: str = Field(default="", max_length=2000)
    manual_overrides: dict[str, Any] = Field(default_factory=dict)


class ReviewAuditEntry(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: int
    opportunity_key: str
    previous_state: ReviewState
    new_state: ReviewState
    reviewer: str
    note: str
    overrides_updated: bool
    created_at: datetime


class StoredOpportunity(BaseModel):
    """Dual-read envelope returned to Opportunity Command Center clients."""

    model_config = ConfigDict(frozen=True)
    opportunity_key: str
    source_origin: SourceOrigin
    opportunity: Opportunity
    verification: OpportunityVerification | None = None
    ranking_explanation: RankingExplanation | None = None
    review_state: ReviewState
    reviewer: str | None = None
    reviewer_note: str = ""
    reviewed_at: datetime | None = None
    manual_overrides: dict[str, Any] = Field(default_factory=dict)
    has_manual_overrides: bool = False
    created_at: datetime
    updated_at: datetime


class CommandCenterIngestResponse(BaseModel):
    evaluated_at_utc: datetime
    evaluated_date_local: str
    timezone: str
    total_received: int
    total_ingested: int
    preserved_overrides_count: int
    items: list[StoredOpportunity]


class CommandCenterListResponse(BaseModel):
    evaluated_at_utc: datetime
    evaluated_date_local: str
    timezone: str
    total: int
    items: list[StoredOpportunity]


def resolve_timezone(tz_name: str) -> ZoneInfo:
    """Validate and resolve an IANA timezone name."""
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown timezone: {tz_name}") from exc


def _sanitize_overrides(overrides: dict[str, Any]) -> dict[str, Any]:
    disallowed = sorted(set(overrides) - ALLOWED_OVERRIDE_FIELDS)
    if disallowed:
        raise ValueError(
            f"Unsupported manual override fields: {', '.join(disallowed)}"
        )
    return dict(overrides)


def _apply_overrides(opportunity: Opportunity, overrides: dict[str, Any]) -> Opportunity:
    if not overrides:
        return opportunity
    model_updates: dict[str, Any] = {}
    metadata = dict(opportunity.metadata)
    for key, value in overrides.items():
        if key == "notes":
            metadata["manual_notes"] = value
        else:
            model_updates[key] = value
    if metadata != opportunity.metadata:
        model_updates["metadata"] = metadata
    return opportunity.model_copy(update=model_updates)


class SQLiteOpportunityStore:
    """Single-host durable SQLite store separating machine snapshots from human state."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS opportunities (
                    opportunity_key TEXT PRIMARY KEY,
                    source_origin TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    verification_json TEXT,
                    explanation_json TEXT,
                    manual_overrides_json TEXT NOT NULL DEFAULT '{}',
                    review_state TEXT NOT NULL DEFAULT 'pending',
                    reviewer TEXT,
                    reviewer_note TEXT NOT NULL DEFAULT '',
                    reviewed_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS review_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    opportunity_key TEXT NOT NULL,
                    previous_state TEXT NOT NULL,
                    new_state TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    note TEXT NOT NULL,
                    overrides_updated INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (opportunity_key) REFERENCES opportunities(opportunity_key)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_review_state ON opportunities(review_state)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_key ON review_audit(opportunity_key)"
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _row_to_stored(row: sqlite3.Row) -> StoredOpportunity:
        raw_opportunity = Opportunity.model_validate_json(row["record_json"])
        overrides: dict[str, Any] = json.loads(row["manual_overrides_json"])
        effective = _apply_overrides(raw_opportunity, overrides)
        verification = (
            OpportunityVerification.model_validate_json(row["verification_json"])
            if row["verification_json"]
            else None
        )
        explanation = (
            RankingExplanation.model_validate_json(row["explanation_json"])
            if row["explanation_json"]
            else None
        )
        reviewed_at = (
            datetime.fromisoformat(row["reviewed_at"]) if row["reviewed_at"] else None
        )
        return StoredOpportunity(
            opportunity_key=str(row["opportunity_key"]),
            source_origin=SourceOrigin(row["source_origin"]),
            opportunity=effective,
            verification=verification,
            ranking_explanation=explanation,
            review_state=ReviewState(row["review_state"]),
            reviewer=str(row["reviewer"]) if row["reviewer"] is not None else None,
            reviewer_note=str(row["reviewer_note"]),
            reviewed_at=reviewed_at,
            manual_overrides=overrides,
            has_manual_overrides=bool(overrides),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    def upsert_analyzed(
        self,
        items: list[Opportunity],
        verifications: list[OpportunityVerification],
        explanations: list[RankingExplanation],
        *,
        source_origin: SourceOrigin = SourceOrigin.API,
        now: datetime | None = None,
    ) -> tuple[list[StoredOpportunity], int]:
        """Insert or update machine snapshots while preserving human edits and review state."""
        timestamp = (now or utc_now()).astimezone(UTC).isoformat()
        stored: list[StoredOpportunity] = []
        preserved_overrides = 0

        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                for item, verification, explanation in zip(
                    items, verifications, explanations, strict=True
                ):
                    key = item.canonical_key
                    existing = connection.execute(
                        "SELECT source_origin, manual_overrides_json, review_state, "
                        "reviewer, reviewer_note, reviewed_at, created_at "
                        "FROM opportunities WHERE opportunity_key = ?",
                        (key,),
                    ).fetchone()
                    record_json = item.model_dump_json()
                    verification_json = verification.model_dump_json()
                    explanation_json = explanation.model_dump_json()

                    if existing is None:
                        connection.execute(
                            "INSERT INTO opportunities ("
                            "opportunity_key, source_origin, record_json, verification_json, "
                            "explanation_json, manual_overrides_json, review_state, "
                            "created_at, updated_at"
                            ") VALUES (?, ?, ?, ?, ?, '{}', ?, ?, ?)",
                            (
                                key,
                                source_origin.value,
                                record_json,
                                verification_json,
                                explanation_json,
                                ReviewState.PENDING.value,
                                timestamp,
                                timestamp,
                            ),
                        )
                    else:
                        overrides: dict[str, Any] = json.loads(
                            existing["manual_overrides_json"]
                        )
                        if overrides:
                            preserved_overrides += 1
                        # Preserve localStorage/manual origin marker once set.
                        kept_origin = str(existing["source_origin"])
                        connection.execute(
                            "UPDATE opportunities SET "
                            "source_origin = ?, record_json = ?, verification_json = ?, "
                            "explanation_json = ?, updated_at = ? "
                            "WHERE opportunity_key = ?",
                            (
                                kept_origin,
                                record_json,
                                verification_json,
                                explanation_json,
                                timestamp,
                                key,
                            ),
                        )
                    row = connection.execute(
                        "SELECT * FROM opportunities WHERE opportunity_key = ?",
                        (key,),
                    ).fetchone()
                    stored.append(self._row_to_stored(row))
                connection.commit()
            except Exception:
                connection.rollback()
                raise

        return stored, preserved_overrides

    def get(self, opportunity_key: str) -> StoredOpportunity | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT * FROM opportunities WHERE opportunity_key = ?",
                (opportunity_key,),
            ).fetchone()
        return self._row_to_stored(row) if row is not None else None

    def list_opportunities(
        self,
        *,
        review_state: ReviewState | None = None,
        source_origin: SourceOrigin | None = None,
        only_review_required: bool = False,
        limit: int = 100,
    ) -> list[StoredOpportunity]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        clauses: list[str] = []
        params: list[object] = []
        if review_state is not None:
            clauses.append("review_state = ?")
            params.append(review_state.value)
        if source_origin is not None:
            clauses.append("source_origin = ?")
            params.append(source_origin.value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM opportunities {where} ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)
        with closing(self._connect()) as connection:
            rows = connection.execute(sql, tuple(params)).fetchall()
        results = [self._row_to_stored(row) for row in rows]
        if only_review_required:
            results = [item for item in results if item.opportunity.review_required]
        return results

    def record_review(
        self,
        opportunity_key: str,
        action: ReviewActionRequest,
        *,
        now: datetime | None = None,
    ) -> StoredOpportunity:
        sanitized_overrides = _sanitize_overrides(action.manual_overrides)
        timestamp = (now or utc_now()).astimezone(UTC).isoformat()

        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                existing = connection.execute(
                    "SELECT * FROM opportunities WHERE opportunity_key = ?",
                    (opportunity_key,),
                ).fetchone()
                if existing is None:
                    raise KeyError(opportunity_key)

                previous_state = ReviewState(existing["review_state"])
                merged_overrides: dict[str, Any] = json.loads(
                    existing["manual_overrides_json"]
                )
                overrides_updated = 0
                if sanitized_overrides:
                    merged_overrides.update(sanitized_overrides)
                    overrides_updated = 1

                connection.execute(
                    "UPDATE opportunities SET "
                    "manual_overrides_json = ?, review_state = ?, reviewer = ?, "
                    "reviewer_note = ?, reviewed_at = ?, updated_at = ? "
                    "WHERE opportunity_key = ?",
                    (
                        json.dumps(merged_overrides, sort_keys=True),
                        action.state.value,
                        action.reviewer,
                        action.note,
                        timestamp,
                        timestamp,
                        opportunity_key,
                    ),
                )
                connection.execute(
                    "INSERT INTO review_audit ("
                    "opportunity_key, previous_state, new_state, reviewer, note, "
                    "overrides_updated, created_at"
                    ") VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        opportunity_key,
                        previous_state.value,
                        action.state.value,
                        action.reviewer,
                        action.note,
                        overrides_updated,
                        timestamp,
                    ),
                )
                updated = connection.execute(
                    "SELECT * FROM opportunities WHERE opportunity_key = ?",
                    (opportunity_key,),
                ).fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise

        return self._row_to_stored(updated)

    def review_history(
        self, opportunity_key: str, *, limit: int = 50
    ) -> list[ReviewAuditEntry]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT * FROM review_audit WHERE opportunity_key = ? "
                "ORDER BY id DESC LIMIT ?",
                (opportunity_key, limit),
            ).fetchall()
        return [
            ReviewAuditEntry(
                id=int(row["id"]),
                opportunity_key=str(row["opportunity_key"]),
                previous_state=ReviewState(row["previous_state"]),
                new_state=ReviewState(row["new_state"]),
                reviewer=str(row["reviewer"]),
                note=str(row["note"]),
                overrides_updated=bool(row["overrides_updated"]),
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def export_dual_read(
        self, *, timezone: str = "UTC", now: datetime | None = None
    ) -> dict[str, Any]:
        """Export current store state with timezone-aware evaluation date."""
        tz = resolve_timezone(timezone)
        evaluated_at = (now or utc_now()).astimezone(UTC)
        items = self.list_opportunities(limit=500)
        return {
            "schema_version": "1.0",
            "evaluated_at_utc": evaluated_at.isoformat(),
            "evaluated_date_local": evaluated_at.astimezone(tz).date().isoformat(),
            "timezone": timezone,
            "total": len(items),
            "items": [item.model_dump(mode="json") for item in items],
        }


# Keep explicit type export for callers.
RecordOrigin = Literal["api", "localstorage_migration", "manual"]
