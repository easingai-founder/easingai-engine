"""Deterministic normalization helpers for source-backed opportunity records."""
from __future__ import annotations
from datetime import timedelta
from edif.models import EvidenceStatus, NormalizeResponse, Opportunity, utc_now

def normalize_opportunities(items: list[Opportunity], freshness_days: int = 30) -> NormalizeResponse:
    unique: dict[str, Opportunity] = {}
    stale_before = utc_now() - timedelta(days=freshness_days)
    for item in items:
        key = item.canonical_key
        existing = unique.get(key)
        if existing is None:
            unique[key] = item
            continue
        existing_time = max(e.retrieved_at for e in existing.evidence)
        item_time = max(e.retrieved_at for e in item.evidence)
        if item_time > existing_time:
            unique[key] = item
    normalized: list[Opportunity] = []
    for item in unique.values():
        newest_evidence = max(e.retrieved_at for e in item.evidence)
        if newest_evidence < stale_before and item.status != EvidenceStatus.CONFLICTED:
            item = item.model_copy(update={"status": EvidenceStatus.STALE})
        normalized.append(item)
    normalized.sort(key=lambda item: (-item.confidence, item.title.casefold()))
    return NormalizeResponse(total_received=len(items), total_unique=len(normalized), items=normalized)
