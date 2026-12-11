"""Deterministic normalization, deduplication and conflict detection."""
from __future__ import annotations

from datetime import timedelta

from edif.models import (
    EvidenceStatus,
    NormalizeResponse,
    Opportunity,
    utc_now,
)


def _conflicting_fields(left: Opportunity, right: Opportunity) -> list[str]:
    fields = ("organizer", "deadline", "eligibility", "benefits")
    conflicts: list[str] = []
    for field in fields:
        left_value = getattr(left, field)
        right_value = getattr(right, field)
        if left_value not in (None, []) and right_value not in (None, []) and left_value != right_value:
            conflicts.append(field)
    return conflicts


def normalize_opportunities(
    items: list[Opportunity], freshness_days: int = 30
) -> NormalizeResponse:
    unique: dict[str, Opportunity] = {}
    conflicts_by_key: dict[str, set[str]] = {}
    stale_before = utc_now() - timedelta(days=freshness_days)

    for item in items:
        key = item.canonical_key
        existing = unique.get(key)
        if existing is None:
            unique[key] = item
            continue

        conflicts_by_key.setdefault(key, set()).update(_conflicting_fields(existing, item))
        existing_time = max(e.retrieved_at for e in existing.evidence)
        item_time = max(e.retrieved_at for e in item.evidence)
        if item_time > existing_time:
            unique[key] = item

    normalized: list[Opportunity] = []
    for key, item in unique.items():
        conflict_fields = sorted(conflicts_by_key.get(key, set()))
        if conflict_fields:
            item = item.model_copy(
                update={
                    "status": EvidenceStatus.CONFLICTED,
                    "conflict_fields": conflict_fields,
                }
            )
        else:
            newest_evidence = max(e.retrieved_at for e in item.evidence)
            if newest_evidence < stale_before and item.status != EvidenceStatus.CONFLICTED:
                item = item.model_copy(update={"status": EvidenceStatus.STALE"})
        normalized.append(item)

    normalized.sort(key=lambda item: (-item.confidence, item.title.casefold()))
    return NormalizeResponse(
        total_received=len(items),
        total_unique=len(normalized),
        items=normalized,
    )
