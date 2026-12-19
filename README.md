# EasingAI Engine

EDIF (EasingAI Data Intelligence Framework) is a provider-agnostic data intelligence and orchestration layer. Signal Radar is its first use case: discover and verify startup programmes, grants, credits, hackathons and developer opportunities.

## Current implementation

- FastAPI service with liveness and readiness endpoints.
- Provider capability contracts and a replaceable adapter interface.
- In-memory provider registry with a safe, empty-by-default demo adapter.
- Deny-by-default spend guard backed by a durable, single-host SQLite reservation ledger for API search/fetch; paid provider operations remain disabled unless explicitly enabled and bounded through environment configuration.
- Normalized source/provenance models and deterministic deduplication/freshness helpers for Signal Radar.
- Automated tests and GitHub Actions CI.

The default demo provider makes no network requests and returns no fabricated records. Usage reservations are persisted in `data/edif_usage.sqlite3` by default; set `EDIF_USAGE_DB_PATH` to choose another local path. The database is single-host only and must not be placed on a shared network filesystem. The `/v1/usage` endpoint exposes today's UTC reservation totals. An optional TinyFish Search adapter is included; it remains disabled unless both `EDIF_ENABLE_TINYFISH_SEARCH=true` and a server-side `TINYFISH_API_KEY` are configured. TinyFish Search is used only within its published free limits; no wallet-metered Agent or Browser calls are made. No database is required.

## Quick start

Requires Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn edif.api:app --reload --env-file .env
```

Open http://127.0.0.1:8000/docs.

## Endpoints

- `GET /health/live` — process liveness.
- `GET /health/ready` — readiness and registered provider count.
- `GET /v1/providers` — provider metadata; never returns credentials.
- `POST /v1/search` — normalized search request routed to an enabled provider.
- `POST /v1/fetch` — fetch up to 10 public source URLs through an enabled fetch provider; local/internal hosts and non-public IPs are rejected.
- `POST /v1/opportunities/normalize` — normalize, deduplicate and rank supplied source-backed opportunity records.

## Configuration

Copy `.env.example` to `.env`. Defaults are intentionally safe: paid providers disabled, daily spend ceiling $0, timeout 10 seconds. The MVP does not call paid services.

## Development checks

```bash
ruff check .
ruff format --check .
mypy src
pytest
```

See [architecture](docs/ARCHITECTURE.md), [operations](docs/OPERATIONS.md), [vendor scorecard](docs/VENDOR_SCORECARD.md), and [agent prompts](docs/AGENT_EXECUTION_PROMPTS.md).
