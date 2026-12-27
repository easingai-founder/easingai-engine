import json
import logging

from fastapi.testclient import TestClient

from edif.api import app
from edif.observability import JsonLogFormatter, MetricsRegistry, sanitize_fields


def test_sanitize_fields_redacts_secrets_case_insensitively() -> None:
    cleaned = sanitize_fields(
        {
            "Authorization": "Bearer top-secret",
            "api_key": "abc123",
            "X-API-Key": "def456",
            "token": "tok",
            "request_id": "req-1",
            "provider_id": "demo-empty",
        }
    )

    assert cleaned["Authorization"] == "[REDACTED]"
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["X-API-Key"] == "[REDACTED]"
    assert cleaned["token"] == "[REDACTED]"
    assert cleaned["request_id"] == "req-1"
    assert cleaned["provider_id"] == "demo-empty"


def test_json_log_formatter_outputs_valid_json_with_redacted_extras() -> None:
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="edif",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="http_request",
        args=(),
        exc_info=None,
    )
    record.structured_fields = {
        "request_id": "req-99",
        "authorization": "Bearer secret",
        "status_code": 200,
    }

    parsed = json.loads(formatter.format(record))
    assert parsed["message"] == "http_request"
    assert parsed["request_id"] == "req-99"
    assert parsed["authorization"] == "[REDACTED]"
    assert parsed["status_code"] == 200


def test_metrics_registry_tracks_provider_and_route_stats() -> None:
    registry = MetricsRegistry()
    registry.record_provider_call("demo-empty", latency_ms=10.0, cost_usd=0.0)
    registry.record_provider_call(
        "demo-empty", latency_ms=30.0, cost_usd=0.0, error=True, timeout=True
    )
    registry.record_http_request("get", "/v1/providers", 200)
    registry.record_http_request("get", "/v1/providers", 401)

    snap = registry.snapshot()
    provider = snap["providers"]["demo-empty"]
    assert provider["requests"] == 2
    assert provider["errors"] == 1
    assert provider["timeouts"] == 1
    assert provider["avg_latency_ms"] == 20.0
    assert provider["max_latency_ms"] == 30.0
    assert snap["routes"]["GET /v1/providers"] == {"2xx": 1, "4xx": 1, "total": 2}


def test_metrics_endpoint_reports_search_and_http_activity(tmp_path, monkeypatch) -> None:
    import edif.api as api
    from edif.sqlite_budget import SQLiteSpendLedger

    test_metrics = MetricsRegistry()
    test_ledger = SQLiteSpendLedger(tmp_path / "metrics-usage.sqlite3")
    monkeypatch.setattr(api, "metrics", test_metrics)
    monkeypatch.setattr(api, "ledger", test_ledger)
    monkeypatch.setattr(api.search_service, "metrics", test_metrics)
    monkeypatch.setattr(api.search_service, "ledger", test_ledger)

    with TestClient(app) as client:
        assert client.post("/v1/search", json={"query": "metrics fixture"}).status_code == 200
        response = client.get("/v1/metrics")

    assert response.status_code == 200
    body = response.json()
    assert body["scope"] == "in_process"
    assert body["providers"]["demo-empty"]["requests"] == 1
    assert body["routes"]["POST /v1/search"]["2xx"] == 1
