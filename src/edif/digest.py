"""Actionable Signal Radar digest generation in JSON and Markdown (M8)."""
from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from edif.models import EvidenceStatus, OpportunityLifecycleStatus, utc_now
from edif.opportunity_store import ReviewState, StoredOpportunity, resolve_timezone


class DigestItem(BaseModel):
    model_config = ConfigDict(frozen=True)
    opportunity_key: str
    title: str
    category: str
    lifecycle_status: str
    verification_status: str
    source_trust_tier: str
    review_state: str
    review_required: bool
    deadline: str | None = None
    source_url: str


class SignalDigest(BaseModel):
    """Structured Signal Radar brief ready for Command Center, n8n, Slack or email."""

    model_config = ConfigDict(frozen=True)
    evaluated_at_utc: datetime
    evaluated_date_local: str
    timezone: str
    total_opportunities: int
    closing_soon: list[DigestItem] = Field(default_factory=list)
    ready_verified: list[DigestItem] = Field(default_factory=list)
    review_queue: list[DigestItem] = Field(default_factory=list)
    conflicted_or_stale: list[DigestItem] = Field(default_factory=list)
    expired_count: int = 0


def _to_digest_item(record: StoredOpportunity) -> DigestItem:
    opp = record.opportunity
    return DigestItem(
        opportunity_key=record.opportunity_key,
        title=opp.title,
        category=opp.category.value,
        lifecycle_status=opp.lifecycle_status.value,
        verification_status=opp.status.value,
        source_trust_tier=opp.source_trust_tier.value,
        review_state=record.review_state.value,
        review_required=opp.review_required,
        deadline=opp.deadline.date().isoformat() if opp.deadline else None,
        source_url=str(opp.evidence[0].source_url),
    )


def build_signal_digest(
    records: list[StoredOpportunity],
    *,
    timezone: str = "UTC",
    now: datetime | None = None,
) -> SignalDigest:
    """Group stored opportunities into actionable operational sections."""
    tz = resolve_timezone(timezone)
    evaluated_at = (now or utc_now()).astimezone(UTC)

    closing_soon: list[DigestItem] = []
    ready_verified: list[DigestItem] = []
    review_queue: list[DigestItem] = []
    conflicted_or_stale: list[DigestItem] = []
    expired_count = 0

    for record in records:
        if record.review_state is ReviewState.REJECTED:
            continue
        opp = record.opportunity
        if opp.lifecycle_status is OpportunityLifecycleStatus.EXPIRED:
            expired_count += 1
            continue
        item = _to_digest_item(record)
        if opp.lifecycle_status is OpportunityLifecycleStatus.CLOSING_SOON:
            closing_soon.append(item)
        if opp.status in {EvidenceStatus.CONFLICTED, EvidenceStatus.STALE}:
            conflicted_or_stale.append(item)
        elif opp.status is EvidenceStatus.VERIFIED and not opp.review_required:
            ready_verified.append(item)
        if opp.review_required and record.review_state is ReviewState.PENDING:
            review_queue.append(item)

    return SignalDigest(
        evaluated_at_utc=evaluated_at,
        evaluated_date_local=evaluated_at.astimezone(tz).date().isoformat(),
        timezone=timezone,
        total_opportunities=len(records),
        closing_soon=closing_soon,
        ready_verified=ready_verified,
        review_queue=review_queue,
        conflicted_or_stale=conflicted_or_stale,
        expired_count=expired_count,
    )


def render_digest_markdown(digest: SignalDigest) -> str:
    """Render a concise, evidence-linked Markdown digest."""
    lines = [
        f"# Signal Radar Digest — {digest.evaluated_date_local} ({digest.timezone})",
        "",
        f"- **Total tracked:** {digest.total_opportunities}",
        f"- **Closing soon (<=7d):** {len(digest.closing_soon)}",
        f"- **Verified & auto-cleared:** {len(digest.ready_verified)}",
        f"- **Pending human review:** {len(digest.review_queue)}",
        f"- **Conflicted / stale:** {len(digest.conflicted_or_stale)}",
        f"- **Expired (omitted):** {digest.expired_count}",
    ]

    def _append_section(heading: str, items: list[DigestItem]) -> None:
        lines.extend(["", f"## {heading}"])
        if not items:
            lines.append("- None.")
            return
        for item in items:
            deadline = item.deadline or "unknown"
            lines.append(
                f"- **{item.title}** (`{item.category}`, deadline: `{deadline}`, "
                f"status: `{item.verification_status}`, trust: `{item.source_trust_tier}`) "
                f"— [source]({item.source_url})"
            )

    _append_section("Closing Soon", digest.closing_soon)
    _append_section("Verified & Ready", digest.ready_verified)
    _append_section("Human Review Queue", digest.review_queue)
    _append_section("Conflicted or Stale", digest.conflicted_or_stale)
    return "\n".join(lines) + "\n"
