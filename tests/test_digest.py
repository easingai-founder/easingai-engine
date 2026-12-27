from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from edif.api import app
from edif.digest import build_signal_digest, render_digest_markdown
from edif.models import Evidence, Opportunity, OpportunityCategory
from edif.opportunity_store import ReviewActionRequest, ReviewState, SQLiteOpportunityStore
from edif.signal_radar import analyze_opportunities

NOW = datetime(2026, 12, 26, 19, 0, tzinfo=UTC)


def test_digest_buckets_opportunities_and_renders_markdown(tmp_path) -> None:
    store = SQLiteOpportunityStore(tmp_path / "digest.sqlite3")
    closing_deadline = NOW + timedelta(days=3)
    expired_deadline = NOW - timedelta(days=2)

    official_verified = Opportunity(
        title="Official Closing Grant",
        category=OpportunityCategory.GRANT,
        deadline=closing_deadline,
        eligibility="Startups",
        benefits=["USD 1000"],
        confidence=0.9,
        evidence=[
            Evidence(
                source_url="https://grants.gov.in/closing",
                excerpt=f"Deadline {closing_deadline.date().isoformat()}. Startups. USD 1000.",
                retrieved_at=NOW,
            )
        ],
    )
    unverified_review = Opportunity(
        title="Unverified Credits",
        category=OpportunityCategory.CREDITS,
        deadline=NOW + timedelta(days=15),
        evidence=[
            Evidence(
                source_url="https://example.org/unverified",
                excerpt="Credits available.",
                retrieved_at=NOW,
            )
        ],
    )
    expired = Opportunity(
        title="Expired Event",
        deadline=expired_deadline,
        evidence=[
            Evidence(
                source_url="https://example.org/expired",
                excerpt=f"Deadline {expired_deadline.date().isoformat()}.",
                retrieved_at=NOW,
            )
        ],
    )
    rejected = Opportunity(
        title="Rejected Program",
        evidence=[Evidence(source_url="https://example.org/rejected", retrieved_at=NOW)],
    )

    analysis = analyze_opportunities(
        [official_verified, unverified_review, expired, rejected],
        now=NOW,
    )
    stored, _ = store.upsert_analyzed(
        analysis.items,
        analysis.verifications,
        analysis.ranking_explanations,
        now=NOW,
    )
    rejected_key = next(item.opportunity_key for item in stored if "Rejected" in item.opportunity.title)
    store.record_review(
        rejected_key,
        ReviewActionRequest(state=ReviewState.REJECTED, reviewer="founder", note="Out of scope"),
        now=NOW,
    )

    digest = build_signal_digest(store.list_opportunities(), timezone="Asia/Kolkata", now=NOW)
    assert digest.evaluated_date_local == "2026-12-27"
    assert [item.title for item in digest.closing_soon] == ["Official Closing Grant"]
    assert [item.title for item in digest.ready_verified] == ["Official Closing Grant"]
    assert [item.title for item in digest.review_queue] == ["Unverified Credits"]
    assert digest.expired_count == 1

    markdown = render_digest_markdown(digest)
    assert "# Signal Radar Digest — 2026-12-27 (Asia/Kolkata)" in markdown
    assert "Official Closing Grant" in markdown
    assert "Rejected Program" not in markdown


def test_digest_api_supports_json_and_markdown_and_rejects_bad_format(tmp_path, monkeypatch) -> None:
    import edif.api as api

    monkeypatch.setattr(api, "opportunity_store", SQLiteOpportunityStore(tmp_path / "api-digest.sqlite3"))
    with TestClient(app) as client:
        json_res = client.get("/v1/command-center/digest?timezone=Asia/Kolkata")
        md_res = client.get("/v1/command-center/digest?timezone=Asia/Kolkata&format=markdown")
        bad_res = client.get("/v1/command-center/digest?format=xml")

    assert json_res.status_code == 200
    assert json_res.json()["timezone"] == "Asia/Kolkata"
    assert md_res.status_code == 200
    assert md_res.text.startswith("# Signal Radar Digest")
    assert bad_res.status_code == 400
