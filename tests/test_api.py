from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from edif.api import app
from edif.models import Evidence, EvidenceStatus, Opportunity, OpportunityCategory, utc_now
from edif.signal_radar import normalize_opportunities

def test_health_and_provider_metadata() -> None:
    with TestClient(app) as client:
        assert client.get("/health/live").json()["status"] == "alive"
        ready = client.get("/health/ready").json()
        assert ready["status"] == "ready"
        providers = client.get("/v1/providers").json()
        assert providers[0]["provider_id"] == "demo-empty"
        assert "api_key" not in providers[0]

def test_search_uses_empty_demo_without_external_calls() -> None:
    with TestClient(app) as client:
        response = client.post("/v1/search", json={"query": "AI startup credits"})
        assert response.status_code == 200
        body = response.json()
        assert body["items"] == []
        assert "No external provider is configured" in body["warnings"][0]

def test_normalization_deduplicates_by_source_and_title() -> None:
    evidence = Evidence(source_url="https://example.org/program", retrieved_at=utc_now())
    one = Opportunity(title="Example Program", category=OpportunityCategory.STARTUP_PROGRAM, evidence=[evidence])
    two = one.model_copy(deep=True)
    result = normalize_opportunities([one, two])
    assert result.total_received == 2
    assert result.total_unique == 1

def test_stale_evidence_is_marked_stale() -> None:
    old = Evidence(source_url="https://example.org/old", retrieved_at=utc_now() - timedelta(days=90))
    item = Opportunity(title="Old Program", evidence=[old])
    result = normalize_opportunities([item], freshness_days=30)
    assert result.items[0].status == EvidenceStatus.STALE

def test_conflicting_source_values_are_flagged() -> None:
    evidence = Evidence(source_url="https://example.org/conflict", retrieved_at=utc_now())
    first = Opportunity(title="Conflicted Grant", deadline=utc_now(), evidence=[evidence])
    second = first.model_copy(update={"deadline": utc_now() + timedelta(days=10)})
    result = normalize_opportunities([first, second])
    assert result.total_unique == 1
    assert result.items[0].status == EvidenceStatus.CONFLICTED
    assert "deadline" in result.items[0].conflict_fields

def test_bearer_auth_protects_api_routes_but_not_health(monkeypatch) -> None:
    monkeypatch.setenv("EDIF_API_KEY", "test-api-key")
    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/v1/providers").status_code == 401
        response = client.get(
            "/v1/providers",
            headers={"Authorization": "Bearer test-api-key"},
        )
        assert response.status_code == 200

def test_fetch_rejects_local_hosts_and_requires_fetch_capability() -> None:
    with TestClient(app) as client:
        local = client.post("/v1/fetch", json={"urls": ["http://localhost/admin"]})
        assert local.status_code == 400
        unavailable = client.post("/v1/fetch", json={"urls": ["https://example.org/source"]})
        assert unavailable.status_code == 404



def test_analyze_endpoint_verifies_claims_and_ranks_verified_first() -> None:
    now = utc_now()
    deadline = now + timedelta(days=7)
    verified = Opportunity(
        title="Verified Program",
        deadline=deadline,
        eligibility="Early-stage founders",
        benefits=["USD 500 in cloud credits"],
        confidence=0.4,
        evidence=[
            Evidence(
                source_url="https://example.org/verified",
                excerpt=(
                    f"Deadline {deadline.date().isoformat()}. "
                    "Early-stage founders. USD 500 in cloud credits."
                ),
                retrieved_at=now,
            )
        ],
    )
    unsupported = Opportunity(
        title="Unsupported Program",
        deadline=deadline,
        eligibility="Early-stage founders",
        benefits=["USD 500 in cloud credits"],
        confidence=0.99,
        evidence=[
            Evidence(
                source_url="https://example.org/unsupported",
                excerpt="Discover our programme and join the community.",
                retrieved_at=now,
            )
        ],
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/opportunities/analyze",
            json={"items": [unsupported.model_dump(mode="json"), verified.model_dump(mode="json")]},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["total_received"] == 2
    assert body["total_unique"] == 2
    assert [item["title"] for item in body["items"]] == [
        "Verified Program",
        "Unsupported Program",
    ]
    assert [item["status"] for item in body["items"]] == ["verified", "unverified"]
    assert [item["status"] for item in body["verifications"]] == [
        "verified",
        "unverified",
    ]
    assert body["verifications"][0]["verified_claim_count"] == 3
    assert body["verifications"][1]["unverified_claim_count"] == 3



def test_analyze_endpoint_ranks_unverified_before_stale_and_conflicted() -> None:
    now = utc_now()
    deadline = now + timedelta(days=7)

    stale = Opportunity(
        title="Stale Program",
        deadline=deadline,
        eligibility="Early-stage founders",
        benefits=["USD 500 in cloud credits"],
        evidence=[
            Evidence(
                source_url="https://example.org/stale",
                excerpt=(
                    f"Deadline {deadline.date().isoformat()}. "
                    "Early-stage founders. USD 500 in cloud credits."
                ),
                retrieved_at=now - timedelta(days=45),
            )
        ],
    )
    unsupported = Opportunity(
        title="Unsupported Program",
        deadline=deadline,
        eligibility="Early-stage founders",
        benefits=["USD 500 in cloud credits"],
        evidence=[
            Evidence(
                source_url="https://example.org/unsupported-2",
                excerpt="Join the programme and meet other founders.",
                retrieved_at=now,
            )
        ],
    )
    conflict_source = "https://example.org/conflicted"
    conflicting_first = Opportunity(
        title="Conflicted Program",
        deadline=deadline,
        evidence=[
            Evidence(
                source_url=conflict_source,
                excerpt=f"Deadline {deadline.date().isoformat()}.",
                retrieved_at=now,
            )
        ],
    )
    conflicting_second = conflicting_first.model_copy(
        update={"deadline": deadline + timedelta(days=1)}
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/opportunities/analyze",
            json={
                "items": [
                    stale.model_dump(mode="json"),
                    conflicting_first.model_dump(mode="json"),
                    conflicting_second.model_dump(mode="json"),
                    unsupported.model_dump(mode="json"),
                ]
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert [item["title"] for item in body["items"]] == [
        "Unsupported Program",
        "Stale Program",
        "Conflicted Program",
    ]
    assert [item["status"] for item in body["items"]] == [
        "unverified",
        "stale",
        "conflicted",
    ]
    assert [item["status"] for item in body["verifications"]] == [
        "unverified",
        "stale",
        "conflicted",
    ]


def test_bearer_auth_rejects_raw_keys_and_malformed_schemes(monkeypatch) -> None:
    monkeypatch.setenv("EDIF_API_KEY", "test-api-key")
    with TestClient(app) as client:
        for authorization in (
            "test-api-key",
            "Basic test-api-key",
            "Bearer",
            "Bearer ",
            "Bearer  test-api-key",
        ):
            response = client.get(
                "/v1/providers",
                headers={"Authorization": authorization},
            )
            assert response.status_code == 401, authorization


def test_bearer_auth_scheme_is_case_insensitive(monkeypatch) -> None:
    monkeypatch.setenv("EDIF_API_KEY", "test-api-key")
    with TestClient(app) as client:
        response = client.get(
            "/v1/providers",
            headers={"Authorization": "bearer test-api-key"},
        )
        assert response.status_code == 200


def test_api_uses_durable_ledger_for_search_and_usage_snapshot(tmp_path, monkeypatch) -> None:
    import edif.api as api
    from edif.sqlite_budget import SQLiteSpendLedger

    test_ledger = SQLiteSpendLedger(tmp_path / "api-usage.sqlite3")
    monkeypatch.setattr(api, "ledger", test_ledger)
    monkeypatch.setattr(api.search_service, "ledger", test_ledger)

    with TestClient(app) as client:
        response = client.post("/v1/search", json={"query": "fixture usage"})
        assert response.status_code == 200
        usage_response = client.get("/v1/usage")

    assert usage_response.status_code == 200
    usage = usage_response.json()
    assert usage["ledger"] == "sqlite_durable_single_host"
    assert usage["requests_by_provider"] == {"demo-empty": 1}
    assert usage["spent_today_usd"] == 0
    assert usage["daily_ceiling_usd"] == 0

    reopened = SQLiteSpendLedger(tmp_path / "api-usage.sqlite3")
    assert reopened.snapshot()["requests_by_provider"] == {"demo-empty": 1}


def test_api_keeps_reservation_when_provider_times_out(tmp_path, monkeypatch) -> None:
    import edif.api as api
    from edif.sqlite_budget import SQLiteSpendLedger

    test_ledger = SQLiteSpendLedger(tmp_path / "timeout-usage.sqlite3")
    monkeypatch.setattr(api, "ledger", test_ledger)

    async def reserve_then_timeout(request, request_id=None):
        provider = api.registry.select(request.provider_id)
        test_ledger.reserve(provider.metadata, api.settings, request_id=request_id)
        raise TimeoutError("fixture timeout")

    monkeypatch.setattr(api.search_service, "search", reserve_then_timeout)

    with TestClient(app) as client:
        response = client.post("/v1/search", json={"query": "fixture timeout"})
        usage_response = client.get("/v1/usage")

    assert response.status_code == 504
    assert usage_response.status_code == 200
    usage = usage_response.json()
    assert usage["requests_by_provider"] == {"demo-empty": 1}
    assert usage["spent_today_usd"] == 0


def test_usage_reservation_history_is_ordered_and_bounded(tmp_path, monkeypatch) -> None:
    import edif.api as api
    from edif.sqlite_budget import SQLiteSpendLedger

    test_ledger = SQLiteSpendLedger(tmp_path / "history.sqlite3")
    monkeypatch.setattr(api, "ledger", test_ledger)
    provider = api.registry.select("demo-empty").metadata
    first_id = test_ledger.reserve(provider, api.settings)
    second_id = test_ledger.reserve(provider, api.settings)

    with TestClient(app) as client:
        response = client.get("/v1/usage/reservations?limit=2")
        invalid = client.get("/v1/usage/reservations?limit=101")

    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["reservation_id"] for item in items] == [second_id, first_id]
    assert all(item["provider_id"] == "demo-empty" for item in items)
    assert all(item["estimated_cost_usd"] == 0 for item in items)
    assert invalid.status_code == 422

def test_usage_reservation_history_correlates_request_id(tmp_path, monkeypatch) -> None:
    import edif.api as api
    from edif.sqlite_budget import SQLiteSpendLedger

    test_ledger = SQLiteSpendLedger(tmp_path / "correlation.sqlite3")
    monkeypatch.setattr(api, "ledger", test_ledger)
    monkeypatch.setattr(api.search_service, "ledger", test_ledger)

    with TestClient(app) as client:
        response = client.post(
            "/v1/search",
            json={"query": "correlation fixture"},
            headers={"X-Request-ID": "fixture-request-123"},
        )
        history = client.get("/v1/usage/reservations")

    assert response.status_code == 200
    assert response.headers["x-request-id"] == "fixture-request-123"
    assert history.status_code == 200
    item = history.json()["items"][0]
    assert item["request_id"] == "fixture-request-123"
    assert item["provider_id"] == "demo-empty"



def test_invalid_request_id_is_replaced_with_safe_generated_id() -> None:
    with TestClient(app) as client:
        response = client.post(
            "/v1/search",
            json={"query": "invalid correlation fixture"},
            headers={"X-Request-ID": "bad value"},
        )

    assert response.status_code == 200
    request_id = response.headers["x-request-id"]
    assert request_id != "bad\nforged-log-entry"
    assert len(request_id) == 36
    assert all(character in "0123456789abcdef-" for character in request_id)


@pytest.mark.parametrize(
    "resolved_address",
    ["127.0.0.1", "10.20.30.40", "169.254.169.254", "::1", "fc00::1"],
)
def test_fetch_rejects_dns_results_that_are_not_public(monkeypatch, resolved_address: str) -> None:
    import edif.api as api

    class FakeLoop:
        async def getaddrinfo(self, host, port, *, type):
            return [(0, type, 0, "", (resolved_address, port))]

    monkeypatch.setattr(api.asyncio, "get_running_loop", lambda: FakeLoop())
    with TestClient(app) as client:
        response = client.post("/v1/fetch", json={"urls": ["https://fixture.example/source"]})
    assert response.status_code == 400
    assert response.json()["detail"] == "Hostname resolves to a non-public IP address"


def test_fetch_rejects_mixed_public_and_private_dns_results(monkeypatch) -> None:
    import edif.api as api

    class FakeLoop:
        async def getaddrinfo(self, host, port, *, type):
            return [
                (0, type, 0, "", ("93.184.216.34", port)),
                (0, type, 0, "", ("192.168.1.20", port)),
            ]

    monkeypatch.setattr(api.asyncio, "get_running_loop", lambda: FakeLoop())
    with TestClient(app) as client:
        response = client.post("/v1/fetch", json={"urls": ["https://fixture.example/source"]})
    assert response.status_code == 400


def test_fetch_fails_closed_when_dns_resolution_fails(monkeypatch) -> None:
    import edif.api as api

    class FakeLoop:
        async def getaddrinfo(self, host, port, *, type):
            raise OSError("fixture DNS failure")

    monkeypatch.setattr(api.asyncio, "get_running_loop", lambda: FakeLoop())
    with TestClient(app) as client:
        response = client.post("/v1/fetch", json={"urls": ["https://fixture.example/source"]})
    assert response.status_code == 400
    assert response.json()["detail"] == "Hostname could not be safely resolved"
