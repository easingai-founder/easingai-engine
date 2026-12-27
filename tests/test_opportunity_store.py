from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from edif.api import app
from edif.models import Evidence, Opportunity, OpportunityCategory, utc_now
from edif.opportunity_store import (
    ReviewActionRequest,
    ReviewState,
    SQLiteOpportunityStore,
    SourceOrigin,
)
from edif.signal_radar import analyze_opportunities

NOW = datetime(2026, 12, 26, 18, 30, tzinfo=UTC)


def _sample_opportunity(title: str = "Startup Credits", deadline_days: int = 5) -> Opportunity:
    deadline = NOW + timedelta(days=deadline_days)
    return Opportunity(
        title=title,
        category=OpportunityCategory.CREDITS,
        deadline=deadline,
        eligibility="Early-stage startups",
        benefits=["USD 1000 credits"],
        confidence=0.85,
        evidence=[
            Evidence(
                source_url="https://startupindia.gov.in/credits",
                excerpt=(
                    f"Deadline {deadline.date().isoformat()}. "
                    "Early-stage startups. USD 1000 credits."
                ),
                retrieved_at=NOW,
            )
        ],
    )


def test_store_preserves_localstorage_origin_overrides_and_review_state(tmp_path) -> None:
    db_path = tmp_path / "opportunities.sqlite3"
    store = SQLiteOpportunityStore(db_path)

    original = _sample_opportunity()
    analysis = analyze_opportunities([original], now=NOW)
    stored, preserved = store.upsert_analyzed(
        analysis.items,
        analysis.verifications,
        analysis.ranking_explanations,
        source_origin=SourceOrigin.LOCALSTORAGE_MIGRATION,
        now=NOW,
    )

    assert len(stored) == 1
    assert preserved == 0
    key = stored[0].opportunity_key
    assert stored[0].source_origin is SourceOrigin.LOCALSTORAGE_MIGRATION
    assert stored[0].review_state is ReviewState.PENDING

    reviewed = store.record_review(
        key,
        ReviewActionRequest(
            state=ReviewState.APPROVED,
            reviewer="founder",
            note="Verified manually against portal.",
            manual_overrides={"eligibility": "DPIIT registered startups", "notes": "Priority Q1"},
        ),
        now=NOW + timedelta(minutes=10),
    )
    assert reviewed.review_state is ReviewState.APPROVED
    assert reviewed.has_manual_overrides is True
    assert reviewed.opportunity.eligibility == "DPIIT registered startups"
    assert reviewed.opportunity.metadata["manual_notes"] == "Priority Q1"

    # Re-ingest updated machine data from API and confirm human edits/state survive.
    updated = original.model_copy(update={"eligibility": "Changed upstream wording"})
    re_analysis = analyze_opportunities([updated], now=NOW + timedelta(hours=1))
    re_stored, re_preserved = store.upsert_analyzed(
        re_analysis.items,
        re_analysis.verifications,
        re_analysis.ranking_explanations,
        source_origin=SourceOrigin.API,
        now=NOW + timedelta(hours=1),
    )

    assert re_preserved == 1
    assert re_stored[0].source_origin is SourceOrigin.LOCALSTORAGE_MIGRATION
    assert re_stored[0].review_state is ReviewState.APPROVED
    assert re_stored[0].opportunity.eligibility == "DPIIT registered startups"
    assert re_stored[0].opportunity.metadata["manual_notes"] == "Priority Q1"

    # Reopen from disk to prove durability.
    reopened = SQLiteOpportunityStore(db_path)
    history = reopened.review_history(key)
    assert len(history) == 1
    assert history[0].previous_state is ReviewState.PENDING
    assert history[0].new_state is ReviewState.APPROVED
    assert history[0].overrides_updated is True

    export = reopened.export_dual_read(timezone="Asia/Kolkata", now=NOW)
    assert export["evaluated_date_local"] == "2026-12-27"
    assert export["total"] == 1


def test_store_rejects_disallowed_override_fields(tmp_path) -> None:
    store = SQLiteOpportunityStore(tmp_path / "opportunities.sqlite3")
    analysis = analyze_opportunities([_sample_opportunity()], now=NOW)
    stored, _ = store.upsert_analyzed(
        analysis.items, analysis.verifications, analysis.ranking_explanations, now=NOW
    )
    key = stored[0].opportunity_key

    with pytest.raises(ValueError, match="Unsupported manual override fields"):
        store.record_review(
            key,
            ReviewActionRequest(
                state=ReviewState.NEEDS_EDIT,
                reviewer="founder",
                manual_overrides={"status": "verified"},
            ),
        )


def test_command_center_api_end_to_end_with_canonical_key_path(tmp_path, monkeypatch) -> None:
    import edif.api as api

    test_store = SQLiteOpportunityStore(tmp_path / "api-opps.sqlite3")
    monkeypatch.setattr(api, "opportunity_store", test_store)

    item = Opportunity(
        title="Command Center API Grant",
        deadline=utc_now() + timedelta(days=4),
        evidence=[
            Evidence(
                source_url="https://example.org/programs/api-grant",
                excerpt="Apply soon.",
                retrieved_at=utc_now(),
            )
        ],
    )

    with TestClient(app) as client:
        ingest = client.post(
            "/v1/command-center/ingest",
            json={
                "items": [item.model_dump(mode="json")],
                "source_origin": "localstorage_migration",
                "timezone": "Asia/Kolkata",
            },
        )
        assert ingest.status_code == 200
        body = ingest.json()
        assert body["total_ingested"] == 1
        assert body["timezone"] == "Asia/Kolkata"
        key = body["items"][0]["opportunity_key"]
        assert "/" in key and "|" in key

        listed = client.get(
            "/v1/command-center/opportunities",
            params={"only_review_required": "true", "timezone": "UTC"},
        )
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        reviewed = client.post(
            f"/v1/command-center/opportunities/{key}/review",
            json={
                "state": "approved",
                "reviewer": "founder",
                "note": "Checked manually.",
                "manual_overrides": {"notes": "Follow up"},
            },
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["review_state"] == "approved"

        history = client.get(f"/v1/command-center/opportunities/{key}/reviews")
        assert history.status_code == 200
        assert len(history.json()) == 1

        exported = client.get("/v1/command-center/export?timezone=Asia/Kolkata")
        assert exported.status_code == 200
        assert exported.json()["total"] == 1

        bad_tz = client.get("/v1/command-center/opportunities?timezone=Mars/Olympus")
        assert bad_tz.status_code == 400
